"""CAIRN new public sensors: source IDs, time validation, provenance & failure isolation."""
import datetime as dt
from pathlib import Path
import tempfile
import unittest

from alternative_sensor_pipeline import (
    MODES,SCHEMA,adapt_usgs,adapt_eonet,adapt_nws,adapt_usace,adapt_coops,
    collect,urls,adapt_uk_tenders,adapt_wiki_edits,adapt_cbp_wait,
)
from behavioral_registry import create,normalize,SCHEMA as REGISTRY_SCHEMA
from family_archive import update as update_family
from ops_pipeline import load_json
from cairn_national_sensors import FEEDS as NATIONAL_FEEDS, xml_parse

UTC=dt.timezone.utc
NOW=dt.datetime(2026,11,20,17,0,tzinfo=UTC)
STAMP="2026-11-20T16:30:00Z"


def sample(mode):
    if mode=="usgs":
        return {"type":"FeatureCollection","features":[{
            "type":"Feature","id":"us6000test",
            "properties":{"mag":5.1,"title":"M 5.1 - offshore test area",
              "time":int(NOW.timestamp()*1000)-120000,
              "updated":int(NOW.timestamp()*1000)-60000,
              "url":"https://earthquake.usgs.gov/earthquakes/eventpage/us6000test"},
            "geometry":{"type":"Point","coordinates":[140.1,24.2,10]},
        }]}
    if mode=="eonet":
        return {"events":[{
            "id":"EONET_TEST_1","title":"Cyclone in test ocean",
            "link":"https://eonet.gsfc.nasa.gov/api/v3/events/EONET_TEST_1",
            "categories":[{"title":"Severe Storms"}],
            "geometry":[{"date":STAMP,"type":"Point",
                         "geometry":{"type":"Point","coordinates":[142,22]}}],
        }]}
    if mode=="nws":
        return {"type":"FeatureCollection","features":[{
            "properties":{
                "id":"https://api.weather.gov/alerts/urn:oid:TEST",
                "event":"Gale Warning","areaDesc":"Test Marine Zone",
                "severity":"Moderate","sent":STAMP,"onset":STAMP,
            },"geometry":None,
        }]}
    if mode=="usace":
        return {"items":[{
            "controlnumber":205788,"noticeno":"205788",
            "issuedate":STAMP,"begindate":STAMP,
            "waterways":"POOL_05A_UPPER_MISSISSIPPI",
            "noticelink":"https://ndc.ops.usace.army.mil/ords/ntni/print_nav_notice?in_nav_notice_number=205788",
        }],"hasMore":False,"count":1}
    if mode=="swpc":
        return [{"product_id":"ALTK05",
                 "issue_datetime":"2026-11-20 16:30:00.000",
                 "message":"Serial Number: 23\\nALERT: Geomagnetic K-index of 5"}]
    if mode=="ripe":
        return [{"msm_id":1001,"timestamp":int(NOW.timestamp())-900,
                 "prb_id":i,"from":f"203.0.113.{i}",
                 "avg":5+i/10} for i in range(1,34)]
    if mode=="tw_power":
        return {"success":"true","result":{"resource_id":"-"},"records":[
            {"curr_load":"2515.6","curr_util_rate":"68"},
            {"fore_peak_dema_load":"2850","publish_time":"115.11.21(六)00:30"},
            {"yday_date":"115.11.20"}]}
    if mode=="ris_bgp":
        return {"status":"ok","data":{"resource":"AS4134","resource_type":"asn",
            "query_endtime":"2026-11-20T16:30:00Z",
            "updates":[{"starttime":"2026-11-20T16:00:00Z",
                        "announcements":15,"withdrawals":None}],
            "sampling_period":1800}}
    if mode=="ons_br":
        return [{"cod_areacarga":"SECO","din_referenciautc":"2026-11-18T15:30:00Z",
                 "val_cargaglobal":42500.2}]
    if mode=="sg_mpa":
        return {"success":True,"result":{
            "resource_id":"d_8f264219109e61fffa87ac64dd5a9a65",
            "total":3048,
            "records":[{"month":"2026-10","vessel_type":kind,
                        "number_of_vessels":count,"gross_tonnage":"2000.0"}
                       for kind,count in (("Container","1100"),("Tanker","900"),
                                          ("Freighter","500"),("Bulk Carrier","310"),
                                          ("Passenger","750"),("Barges","240"),
                                          ("Tug","460"),("Miscellaneous","120"))]}}
    if mode=="cbp_wait":
        return [{"port_number":"3004","port_name":"Synthetic test crossing",
                 "crossing_name":"Border Bridge","date":NOW.strftime("%m/%d/%Y"),
                 "time":"16:30:00","port_status":"Open",
                 "commercial_vehicle_lanes":{"standard_lanes":{
                    "delay_minutes":"22","lanes_open":"2",
                    "operational_status":"delay","update_time":"At 4:30 pm EST"}},
                 "border":"Mexican Border"}]
    if mode=="uk_tenders":
        return {"releases":[{"id":"ocds-release-test","ocid":"ocds-uk-test",
            "date":STAMP,"tag":["tender"],
            "tender":{"title":"Synthetic public procurement opportunity"},
            "buyer":{"name":"Public agency"}}]}
    if mode=="wiki_edits":
        return {"query":{"recentchanges":[
            {"title":"Synthetic transport history","timestamp":STAMP,"rcid":1,
             "user":"PRIVATE_SHOULD_NOT_APPEAR","anon":True},
            {"title":"Synthetic transport history","timestamp":STAMP,"rcid":2},
            {"title":"Synthetic weather history","timestamp":STAMP,"rcid":3}]}}
    if mode=="bmkg_quake":
        return {"Infogempa":{"gempa":[{
            "DateTime":STAMP,"Coordinates":"-7.99,121.31",
            "Magnitude":"5.4","Kedalaman":"10 km",
            "Wilayah":"Synthetic Sulawesi offshore event","Potensi":"Tidak berpotensi tsunami"}]}}
    if mode in ("bmkg_nowcast","inmet_br","imd_in","saws_za"):
        link=NATIONAL_FEEDS[mode]
        xml=('<?xml version="1.0"?><rss version="2.0"><channel>'+
             '<title>National official alerts</title><item><guid>test-20261120</guid>'+
             '<title>Synthetic official rainfall notice</title><link>'+link+'</link>'+
             '<pubDate>Fri, 20 Nov 2026 16:30:00 GMT</pubDate></item></channel></rss>')
        return xml_parse(xml.encode())
    if mode=="coops":
        return {"metadata":{"id":"9414290","name":"San Francisco"},
          "data":[{"t":"2026-11-20 16:30","v":"0.82","s":"0.02",
                   "f":"0,0,0,0","q":"v"}]}
    if mode=="ooni":
        return {"result":[
            {"probe_cc":"IR","measurement_count":120,"anomaly_count":96,"confirmed_count":4,"failure_count":0,"ok_count":20},
            {"probe_cc":"US","measurement_count":200,"anomaly_count":2,"confirmed_count":0,"failure_count":0,"ok_count":198},
        ]}
    if mode=="gpsjam":
        return ("date,suspect,num_bad_aircraft_hexes,source\n"
                "2026-11-18,false,410,merged\n"
                "2026-11-19,false,520,merged\n")
    if mode=="gpsjam_h3":
        return ("hex,count_good_aircraft,count_bad_aircraft\n"
                "842c933ffffffff,80,40\n"
                "842c937ffffffff,40,20\n")
    if mode=="fx_stress":
        rates={}
        base=dt.date(2026,10,25)
        for i in range(22):
            d=(base+dt.timedelta(days=i)).isoformat()
            rates[d]={"TRY":34.0+(0.05*i),"BRL":5.70,"KRW":1380.0,"PLN":4.0}
        rates["2026-11-19"]={"TRY":34.1,"BRL":5.70,"KRW":1380.0,"PLN":4.0}
        rates["2026-11-20"]={"TRY":35.8,"BRL":5.71,"KRW":1381.0,"PLN":4.01}
        return {"amount":1.0,"base":"USD","rates":rates}
    if mode=="gdacs":
        xml=('<?xml version="1.0"?><rss version="2.0" xmlns:gdacs="http://www.gdacs.org"><channel>'
             '<title>GDACS</title><item><guid>EQ1581999</guid>'
             '<title>Orange earthquake (Magnitude 6.2M) in Synthetic Trench</title>'
             '<link>http://www.gdacs.org/report.aspx?eventtype=EQ&amp;eventid=1581999</link>'
             '<pubDate>Fri, 20 Nov 2026 16:30:00 GMT</pubDate>'
             '<gdacs:alertlevel>Orange</gdacs:alertlevel>'
             '<gdacs:eventtype>EQ</gdacs:eventtype>'
             '<gdacs:country>Japan</gdacs:country>'
             '<point>36.5 141.2</point>'
             '</item></channel></rss>')
        return xml_parse(xml.encode())
    if mode=="wiki_chokepoint_revs":
        return {"query":{"pages":{"12345":{"pageid":12345,"title":"Strait of Hormuz",
            "revisions":[{"timestamp":STAMP,"revid":1,"size":50000}]}}}}
    if mode=="voidly_censorship":
        return {"dataAsOf":STAMP,"countries":[
            {"code":"CN","country":"China","score":57,"level":"high","trend":"stable",
             "samples":215000,"shrunkRate":0.57,"ingestionAsOf":STAMP,
             "blocked":["Signal","Tor","WhatsApp"]},
            {"code":"US","country":"United States","score":5,"level":"low","trend":"stable",
             "samples":50000,"shrunkRate":0.01,"ingestionAsOf":STAMP,"blocked":[]},
        ]}
    if mode=="phantom_airspace":
        return {"hours":24,"aircraft_count":1,"crossing_count":1,"crossings":[
            {"event_id":"airspace-crossing:test:W103:"+STAMP,"when":STAMP,
             "who":{"icao24":"ae1234","callsign":"TEST01"},
             "what":{"transition":"entered","airspace":{"feature_id":"faa:W103","name":"W-103","restriction_label":"Special use airspace"}},
             "where":{"lat":42.97,"lon":-70.78}}
        ]}


def fake(url):
    if "data.bmkg.go.id" in url:return sample("bmkg_quake")
    if "www.bmkg.go.id" in url:return sample("bmkg_nowcast")
    if "apiprevmet3.inmet.gov.br" in url:return sample("inmet_br")
    if "in-imd-en/" in url:return sample("imd_in")
    if "za-saws-en/" in url:return sample("saws_za")
    if "earthquake.usgs.gov" in url:return sample("usgs")
    if "eonet.gsfc.nasa.gov" in url:return sample("eonet")
    if "api.weather.gov" in url:return sample("nws")
    if "ndc.ops.usace.army.mil" in url:return sample("usace")
    if "api.tidesandcurrents.noaa.gov" in url:return sample("coops")
    if "services.swpc.noaa.gov" in url:return sample("swpc")
    if "atlas.ripe.net" in url:return sample("ripe")
    if "find-tender.service.gov.uk" in url:return sample("uk_tenders")
    if "bwt.cbp.gov" in url:return sample("cbp_wait")
    if "service.taipower.com.tw" in url:return sample("tw_power")
    if "stat.ripe.net" in url:
        from urllib.parse import parse_qs,urlsplit
        asn=parse_qs(urlsplit(url).query)["resource"][0]
        d=sample("ris_bgp")
        d["data"]["resource"]=asn
        return d
    if "apicarga.ons.org.br" in url:
        from urllib.parse import parse_qs,urlsplit
        area=parse_qs(urlsplit(url).query)["cod_areacarga"][0]
        return [{**r,"cod_areacarga":area} for r in sample("ons_br")]
    if "data.gov.sg" in url:return sample("sg_mpa")
    if "api.ooni.io" in url:return sample("ooni")
    if "gpsjam.org/data/manifest.csv" in url:return sample("gpsjam")
    if "gpsjam.org/data/merged/" in url:return sample("gpsjam_h3")
    if "api.frankfurter.app" in url:return sample("fx_stress")
    if "www.gdacs.org" in url:return sample("gdacs")
    if "prop=revisions" in url:
        from urllib.parse import parse_qs,urlsplit
        title=(parse_qs(urlsplit(url).query).get("titles") or ["Strait_of_Hormuz"])[0]
        d=sample("wiki_chokepoint_revs")
        d["query"]["pages"]["12345"]["title"]=title.replace("_"," ")
        return d
    if "api.voidly.ai" in url:return sample("voidly_censorship")
    if "phantom.labs.jamessawyer.co.uk" in url:return sample("phantom_airspace")
    if ".wikipedia.org" in url:return sample("wiki_edits")
    raise ValueError("Unexpected source host")


class AlternativeSensorTests(unittest.TestCase):
    def test_all_adapters_stable_identity_and_original_source_context(self):
        for mode,adapter in (("usgs",adapt_usgs),("eonet",adapt_eonet),
                             ("nws",adapt_nws),("usace",adapt_usace),
                             ("coops",adapt_coops),("uk_tenders",adapt_uk_tenders),
                             ("wiki_edits",adapt_wiki_edits),("cbp_wait",adapt_cbp_wait)):
            with self.subTest(mode=mode):
                row=adapter(sample(mode),NOW,urls(mode,NOW)[0])[0]
                self.assertTrue(row["source_url"].startswith("https://"))
                self.assertEqual(row["provider"],mode)
                self.assertFalse(row.get("warning_approved",False))
                self.assertTrue(row["id"].startswith(mode+":"))
                if mode in ("usace","uk_tenders"):
                    self.assertIsNotNone(row["published_at"])
                elif mode=="cbp_wait":
                    # CBP supplies port-local wall clocks; no invented UTC event time.
                    self.assertIsNone(row["event_at"])
                    self.assertFalse(row["source_measurement"]["source_timezone_resolved"])
                else:
                    self.assertIsNotNone(row["event_at"])
                self.assertEqual(row["observed_at"],"2026-11-20T17:00:00Z")
                self.assertNotIn("calibrated_metric",row)
                self.assertIn("not_",row["claim_level"])

    def test_real_zero_event_is_not_error_but_wrong_schema_is(self):
        self.assertEqual(adapt_usgs({"type":"FeatureCollection","features":[]},NOW,
                         urls("usgs",NOW)[0]),[])
        with self.assertRaisesRegex(ValueError,"schema"):
            adapt_eonet({"unexpected":[]},NOW,urls("eonet",NOW)[0])
        with self.assertRaisesRegex(ValueError,"validated"):
            adapt_usace({"items":[{"id":"X"}]},NOW,urls("usace",NOW)[0])

    def test_failed_source_keeps_prior_latest_and_health_marks_missing(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)
            collect(state,clock=lambda:NOW,fetcher=fake,selected=("usgs","eonet"))
            previous=load_json(state/"latest"/"eonet.json")
            def outage(url):
                if "eonet" in url:raise TimeoutError("Provider timed out")
                return fake(url)
            current=collect(state,clock=lambda:NOW+dt.timedelta(hours=2),
                            fetcher=outage,selected=("usgs","eonet"))
            self.assertEqual(current["usgs"]["status"],"collected")
            self.assertEqual(current["eonet"]["status"],"unavailable")
            self.assertEqual(current["eonet"]["records"],None)
            self.assertEqual(load_json(state/"latest"/"eonet.json"),previous)
            self.assertEqual(load_json(state/"health"/"eonet.json")["missingness"],
                             "not_measured_not_zero")

    def test_all_sources_join_registry_without_automatic_warnings(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)
            got=collect(state,clock=lambda:NOW,fetcher=fake)
            self.assertEqual(set(got),set(MODES))
            self.assertEqual(got["coops"]["source_queries_attempted"],3)
            self.assertEqual(got["usace"]["source_queries_attempted"],3)
            self.assertEqual(got["wiki_edits"]["source_queries_attempted"],14)
            self.assertEqual(got["sg_mpa"]["records"],8)
            self.assertEqual(got["ons_br"]["records"],4)
            self.assertEqual(got["tw_power"]["records"],1)
            self.assertEqual(got["ris_bgp"]["records"],6)
            self.assertEqual(got["coops"]["status"],"partial")
            reg=create(state,clock=lambda:NOW,run_id="integration",write=True)
            self.assertEqual(reg["schema"],REGISTRY_SCHEMA)
            providers={r["collection_mode"] for r in reg["records"]}
            self.assertEqual(providers,set(MODES))
            for row in reg["records"]:
                self.assertFalse(row["alert_eligible"])
                self.assertFalse(row["warning_approved"])
                self.assertIsNotNone(row["information_root"])
                self.assertTrue(row["source_url"].startswith("https://"))
            for mode in MODES:
                self.assertEqual(reg["source_health"][mode]["status"],
                    "current" if mode in ("usgs","swpc","ripe") else "current_partial")
                self.assertTrue(reg["source_health"][mode]["first_provider_baseline"])
            families=update_family(state,clock=NOW,write=False)
            self.assertTrue(families["record_count_total"]>=5)
            self.assertEqual(families["alerts_promoted"],0)
            self.assertTrue(all(row.get("source_family")!="commercial_media"
                                for row in reg["records"]))

    def test_source_clock_and_unverified_geography_are_not_promoted(self):
        row=adapt_usgs(sample("usgs"),NOW,urls("usgs",NOW)[0])[0]
        item,err=normalize("usgs",row,NOW)
        self.assertIsNone(err)
        self.assertEqual(item["geography"]["precision"],"source_supplied_point_only")
        self.assertIsNone(item["geography"]["key"])
        self.assertEqual(item["source_measurement"]["baseline_status"],
                         "not_calibrated")
        row["event_at"]="2026-11-21T18:00:00Z"
        item,err=normalize("usgs",row,NOW)
        self.assertIsNone(item)
        self.assertEqual(err,"source_clock_after_observation")

    def test_cbp_wait_delay_not_interpreted_as_vehicle_volume(self):
        row=adapt_cbp_wait(sample("cbp_wait"),NOW,urls("cbp_wait",NOW)[0])[0]
        self.assertEqual(row["source_measurement"]["value"],22)
        self.assertTrue(row["source_measurement"]["not_a_vehicle_throughput_measurement"])
        self.assertEqual(row["geography"]["key"],"us-border-port:3004")
        self.assertIsNone(row["geography"]["latitude"])
        self.assertFalse(row.get("warning_approved",False))
        self.assertIsNone(row["event_at"])
        self.assertFalse(row["source_measurement"]["source_timezone_resolved"])
        data=sample("cbp_wait")
        data[0]["date"]=(NOW-dt.timedelta(days=3)).strftime("%m/%d/%Y")
        with self.assertRaisesRegex(ValueError,"current-date"):
            adapt_cbp_wait(data,NOW,urls("cbp_wait",NOW)[0])

    def test_public_wiki_edit_sample_has_no_editor_identifiers(self):
        rows=adapt_wiki_edits(sample("wiki_edits"),NOW,urls("wiki_edits",NOW)[0])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["source_measurement"]["value"],3)
        self.assertEqual(rows[0]["source_measurement"]["distinct_articles_in_sample"],2)
        self.assertNotIn("PRIVATE_SHOULD_NOT_APPEAR",str(rows))
        self.assertNotIn("user",str(rows).lower())

    def test_uk_tender_requires_timestamps_and_identifiers(self):
        rows=adapt_uk_tenders(sample("uk_tenders"),NOW,urls("uk_tenders",NOW)[0])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["published_at"],STAMP)
        self.assertIn("not_fulfillment",rows[0]["claim_level"])
        with self.assertRaisesRegex(ValueError,"schema"):
            adapt_uk_tenders({"releases":{}},NOW,urls("uk_tenders",NOW)[0])

    def test_independent_provider_failure_does_not_block_healthy_provider(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)
            result=collect(state,clock=lambda:NOW,selected=("uk_tenders","wiki_edits"),
                fetcher=lambda url: (_ for _ in ()).throw(TimeoutError("Unavailable"))
                if "find-tender" in url else fake(url))
            self.assertEqual(result["uk_tenders"]["status"],"unavailable")
            self.assertEqual(result["wiki_edits"]["status"],"partial")
            self.assertEqual(len(load_json(state/"latest"/"wiki_edits.json")["records"]),14)

    def test_station_partial_failure_is_not_a_complete_zero(self):
        def partial(url):
            if "station=8724580" in url:raise TimeoutError("No station record")
            return fake(url)
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)
            out=collect(state,clock=lambda:NOW,fetcher=partial,selected=("coops",))
            h=out["coops"]
            self.assertEqual(h["status"],"partial")
            self.assertEqual(h["source_queries_ok"],2)
            self.assertEqual(h["records"],2)
            self.assertEqual(len(load_json(state/"latest"/"coops.json")["records"]),2)


if __name__=="__main__":unittest.main()
