import json
from pathlib import Path
import tempfile
import unittest
from dashboard.collect_layers import (
    aircraft, advisories, amsa_maritime, coord, embassy_mentions,
    extract_faa_text_geometry, extract_nautical_geometry, maritime,
    nga_maritime, notices, tfr_detail, Collector,
)

class MapLayersTest(unittest.TestCase):
    def test_aircraft_uses_position_time_and_rejects_missing_coordinates(self):
        row = ['abc', 'TEST  ', 'US', 1700000000, 1700000005, 45, 25, 3000, False, 100, 90, 0, None, 3000]
        result = aircraft({'time':1700000010, 'states':[row, [*row[:5], None, *row[6:]]]})
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['observed_at'], '2023-11-14T22:13:20+00:00')
        self.assertFalse(coord(float('nan'), 20))
        self.assertFalse(coord(True, 20))

    def test_advisory_levels_and_departures_are_separate(self):
        xml = b'''<rss><channel><item><title>Example - Level 4: Do Not Travel</title>
        <link>https://travel.state.gov/example</link><pubDate>Sat, 07 Nov 2026 12:00:00 GMT</pubDate>
        <description>Ordered departure. See full source.</description></item></channel></rss>'''
        rows = advisories(xml)
        self.assertEqual(rows[0]['level'], 4)
        self.assertEqual(rows[0]['country'], 'Example')
        mention = embassy_mentions(xml)[0]
        self.assertTrue(mention['notice_only'])
        self.assertIn('not a verified current', mention['detail'])
        with self.assertRaises(ValueError):
            advisories(xml.replace(b'travel.state.gov', b'example.com'))
        self.assertEqual(embassy_mentions(xml.replace(b'Ordered departure', b'Do not rely on evacuation')), [])

    def test_faa_coordinates_validity_and_schedule(self):
        xml = b'''<root><Not><codeTimeZone>UTC</codeTimeZone><dateEffective>2026-11-07T10:00:00</dateEffective>
        <dateExpire>2026-11-07T12:00:00</dateExpire><TFRAreaGroup><abdMergedArea>
        <Avx><codeType>GRC</codeType><codeDatum>WGE</codeDatum><geoLat>25N</geoLat><geoLong>045W</geoLong></Avx>
        <Avx><codeType>GRC</codeType><codeDatum>WGE</codeDatum><geoLat>26N</geoLat><geoLong>045W</geoLong></Avx>
        <Avx><codeType>GRC</codeType><codeDatum>WGE</codeDatum><geoLat>25N</geoLat><geoLong>044W</geoLong></Avx>
        </abdMergedArea></TFRAreaGroup></Not></root>'''
        row = tfr_detail(xml, {'notam_id':'6/1234'})[0]
        ring = row['geometry']['coordinates'][0][0]
        self.assertEqual(ring[0], [-45,25])
        self.assertEqual(ring[0], ring[-1])
        self.assertTrue(row['valid_until'].endswith('+00:00'))
        with self.assertRaises(ValueError):
            tfr_detail(xml.replace(b'UTC', b'EST'), {'notam_id':'6/1234'})

    def test_import_requires_validity_and_valid_geometry(self):
        row = {'id':'closure', 'title':'Closure', 'source':'Authority', 'url':'https://example.org/notice',
               'valid_from':'2026-11-07T10:00:00Z', 'valid_until':'2026-11-07T12:00:00Z',
               'geometry':{'type':'Polygon', 'coordinates':[[[200, 20]]]}}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'notices.json'
            p.write_text(json.dumps({'maritime':[row]}))
            with self.assertRaises(ValueError):
                notices(p, 'maritime')

    def test_reviewed_source_defined_circles_and_boxes(self):
        base = {'id':'notice-1', 'title':'Official temporary restriction',
                'source':'Fictional authority (synthetic test)', 'url':'https://example.org/notice',
                'valid_from':'2026-11-07T10:00:00Z','valid_until':'2026-11-09T12:00:00Z'}
        area = {**base, 'geometry':{'type':'Circle','center':[52.0,20.0],'radius_km':220}}
        rectangle = {**base,'id':'notice-2',
                     'geometry':{'type':'BBox','coordinates':[[177,10],[-178,15]]}}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'areas.json'
            def valid(rows):
                p.write_text(json.dumps({'airspace':rows}))
                return notices(p, 'airspace')
            self.assertEqual(len(valid([area, rectangle])),2)
            for bad_radius in [-1, 0, 3501, float('nan'), True]:
                with self.subTest(radius=bad_radius):
                    with self.assertRaises(ValueError):
                        valid([{**area,'geometry':{**area['geometry'],'radius_km':bad_radius}}])
            for invalid_box in [
                [[52,22],[50,19]], # reverse latitude
                [[-175,10],[175,15]], # exceeds 180 degree width
                [[190,10],[191,12]], # invalid longitude
            ]:
                with self.subTest(box=invalid_box):
                    with self.assertRaises(ValueError):
                        valid([{**rectangle,'geometry':{'type':'BBox','coordinates':invalid_box}}])
            with self.assertRaises(ValueError):
                valid([{**area,'geometry':{'type':'Circle','center':[52,91],
                                          'radius_km':100}}])

    def test_source_failure_clears_old_measurements(self):
        c = Collector()
        c.update('aircraft', lambda:[{'id':'old'}], 'test')
        def fail():
            raise ValueError('secret must not be emitted')
        c.update('aircraft', fail, 'test')
        layer = c.payload['layers']['aircraft']
        self.assertEqual(layer['records'], [])
        self.assertEqual(layer['status'], 'unavailable')
        self.assertNotIn('secret', layer['message'])

    def test_maritime_only_published_explicit_restrictions(self):
        base = {'id':'one','status':'PUBLISHED','descs':[{'lang':'en','title':'Entrance closed for traffic'}],
                'publishDateFrom':1700000000000, 'parts':[{'eventDates':[{'fromDate':1700000000000}],
                    'geometry':{'features':[{'geometry':{'type':'Point','coordinates':[10,55]}}]}}]}
        rows = maritime([base])
        self.assertEqual(rows[0]['lon'],10)
        self.assertIsNone(rows[0]['valid_until'])
        self.assertTrue(rows[0]['in_force'])
        self.assertEqual(maritime([{**base,'status':'CANCELLED'}]), [])
        self.assertEqual(maritime([{**base,'descs':[{'lang':'en','title':'Light buoy unlit'}]}]), [])

    def test_faa_text_fallback_polygons_lines_and_circles(self):
        poly_xml = b'''<root><Not><codeTimeZone>UTC</codeTimeZone><dateEffective>2026-11-07T10:00:00</dateEffective>
        <dateExpire>2026-11-07T12:00:00</dateExpire><TFRAreaGroup>
        <txtDescrUSNS>AREA BOUNDED BY 312451N0972859W TO 312458N0972850W TO 312350N0972850W TO 312451N0972859W</txtDescrUSNS>
        </TFRAreaGroup></Not></root>'''
        poly_row = tfr_detail(poly_xml, {'notam_id':'6/0543'})[0]
        self.assertEqual(poly_row['geometry']['type'], 'Polygon')
        self.assertEqual(poly_row['geometry']['coordinates'][0][0], poly_row['geometry']['coordinates'][0][-1])
        self.assertEqual(len(poly_row['geometry']['coordinates'][0]), 4)

        line_xml = poly_xml.replace(
            b'AREA BOUNDED BY 312451N0972859W TO 312458N0972850W TO 312350N0972850W TO 312451N0972859W',
            b'294543N1023336W TO 255737N0970833W',
        )
        line_row = tfr_detail(line_xml, {'notam_id':'6/1207'})[0]
        self.assertEqual(line_row['geometry']['type'], 'LineString')
        self.assertEqual(len(line_row['geometry']['coordinates']), 2)

        circle_geo, pt = extract_faa_text_geometry('5 NM RADIUS OF 312451N0972859W')
        self.assertIsNone(pt)
        self.assertEqual(circle_geo['type'], 'Circle')
        self.assertAlmostEqual(circle_geo['radius_km'], 9.26, places=2)

    def test_nautical_closure_geometry_from_nga_and_amsa(self):
        geo, pt = extract_nautical_geometry(
            'GUNNERY EXERCISES IN AREA BOUNDED BY 26-10.0N 056-10.0E, '
            '26-25.0N 056-30.0E, 25-55.0N 056-35.0E.'
        )
        self.assertIsNone(pt)
        self.assertEqual(geo['type'], 'Polygon')
        self.assertEqual(geo['coordinates'][0][0], geo['coordinates'][0][-1])

        nga = nga_maritime([{
            'navArea': 'NAVAREA IX', 'msgNumber': '42', 'msgYear': '26',
            'subject': 'RED SEA HAZARDOUS OPERATIONS',
            'issueDate': '2026-12-30T12:00:00Z',
            'text': 'PROHIBITED AREA WITHIN 12 NM OF 13-15.0N 042-50.0E.',
        }])
        self.assertEqual(len(nga), 1)
        self.assertEqual(nga[0]['geometry']['type'], 'Circle')
        self.assertAlmostEqual(nga[0]['geometry']['radius_km'], 22.224, places=2)
        self.assertTrue(nga[0]['in_force'])

        html_doc = '''<html><body>
        <p>SECURITE<br>NAVAREA X 088/26<br>301200Z DEC 26<br>
        LIVE FIRING IN AREA BOUNDED BY 20-00.0S 150-00.0E, 20-30.0S 150-00.0E,
        20-30.0S 150-30.0E, 20-00.0S 150-00.0E.<br>NNNN</p>
        <p>SECURITE<br>AUSCOAST WARNING 120/26<br>291651Z MAR 26<br>
        UNDERWATER OPERATIONS IN AN AREA BOUNDED BY 12-54.90S TO 12-59.90S AND 124-25.10E TO 124-35.10E
        2.5NM CLEARANCE REQUESTED.<br>NNNN</p>
        <p>SECURITE<br>AUSCOAST WARNING 347/26<br>020821Z NOV 26<br>
        FROM 20-15.96` S 114-53.96` E TO 20-41.38` S 115-24.69` E CLEARANCE REQUESTED.<br>NNNN</p>
        </body></html>'''
        amsa = amsa_maritime(html_doc)
        self.assertEqual(len(amsa), 3)
        self.assertEqual(amsa[0]['geometry']['type'], 'Polygon')
        self.assertEqual(amsa[1]['geometry']['type'], 'BBox')
        self.assertEqual(amsa[2]['geometry']['type'], 'LineString')
