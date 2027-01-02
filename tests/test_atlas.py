"""Interface regression tests: forbid fake severity, locations and timeline dates."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from dashboard.build_atlas import generate, ANCHORS, STATE_MAP

class GlobeBuildTests(unittest.TestCase):
    def test_every_case_anchor_is_approximate_and_mapped_to_real_case(self):
        self.assertEqual(len(ANCHORS), 10)
        self.assertNotIn("Critical", STATE_MAP)
        for lat, lon, area in ANCHORS.values():
            self.assertTrue(-90 <= lat <= 90 and -180 <= lon <= 180 and area)

    def test_build_with_existing_curated_dossiers(self):
        with tempfile.TemporaryDirectory() as temp:
            site=Path(temp)
            (site/"index.html").write_text("<html>Original source-linked watchboard</html>")
            (site/"hotspots.json").write_text(json.dumps({"asof":"2026-11-06",
                "hotspots":[{"id":"gdelt_BILAT_FOO_BAR","scope":"Algorithmic lead"}],
                "collection_summary":"7/7 recent"}))
            (site/"collection_status.json").write_text('{"gdelt":{"recent_days":7,"baseline_days":28}}')
            result=generate(site,generated="2026-11-07T18:00:00+00:00")
            self.assertEqual(len(result["hotspots"]),10)
            self.assertTrue(result["reports"])
            self.assertEqual(result["algorithmic_unlocated_count"],1)
            self.assertFalse(any(h["severity"]=="critical" for h in result["hotspots"]))
            self.assertFalse(any(h["new_evidence"] for h in result["hotspots"]))
            self.assertTrue(all("Approximate theater" in h["coordinate_precision"] for h in result["hotspots"]))
            self.assertTrue(all("not" in r["location_precision"].lower() or "no" in r["location_precision"].lower() for r in result["reports"]))
            self.assertTrue((site/"classic.html").exists())
            self.assertIn("Original source-linked watchboard",(site/"classic.html").read_text())
            self.assertIn("CAIRN | Alternative Indicator Early Warning",(site/"index.html").read_text())
            self.assertTrue((site/"dashboard"/"countries.geojson").exists())
            self.assertTrue((site/"dashboard"/"atlas.js").exists())
            self.assertEqual(json.loads((site/"atlas.json").read_text())["asof"],"2026-11-06")

    def test_new_assessment_pulses_only_when_brief_is_recent_and_has_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            site=Path(temp)
            (site/"index.html").write_text("<html>old</html>")
            (site/"hotspots.json").write_text('{"asof":"2026-11-06"}')
            (site/"ops").mkdir()
            (site/"ops"/"decision_briefs.json").write_text(json.dumps({
                "generated_at":"2026-11-07T17:00:00Z",
                "cases":[{"id":"taiwan","collection_priority":"Investigate market repricing",
                          "what_changed":"A defined contract moved",
                          "source_evidence":[{"title":"Taiwan blockade", "published_at":None,
                                             "source_url":"https://example.org/case"}]}]}))
            a=generate(site,generated="2026-11-07T18:00:00+00:00")
            taiwan=next(x for x in a["hotspots"] if x["id"]=="taiwan")
            self.assertTrue(taiwan["new_evidence"])
            self.assertEqual(taiwan["new_evidence_count"],1)
            # Missing publication time cannot be given a fabricated reporting date.
            self.assertFalse(any(r["id"].startswith("taiwan:new") for r in a["reports"]))
            stale=generate(site,generated="2026-11-09T22:00:00+00:00")
            self.assertFalse(next(x for x in stale["hotspots"] if x["id"]=="taiwan")["new_evidence"])

    def test_world_geometry_has_real_country_polygons(self):
        from dashboard.build_atlas import WEB
        geo=json.loads((WEB/"countries.geojson").read_text())
        self.assertGreater(len(geo["features"]),150)
        self.assertTrue(all(f["geometry"]["type"] in ("Polygon","MultiPolygon") for f in geo["features"]))

    def test_globe_events_classify_tiers_and_sort_newest_first(self):
        import datetime as dt
        from dashboard.build_atlas import _build_globe_events, _country_centroids

        centers = _country_centroids()
        registry = {
            "records": [
                {
                    "id": "off-high",
                    "collection_mode": "official",
                    "source_family": "official_advisory",
                    "provider": "State Dept",
                    "title": "Iran - Level 4: Do Not Travel",
                    "observed_at": "2026-12-08T09:00:00Z",
                    "source_url": "https://travel.state.gov/ir",
                    "geography": {"key": "country:IR", "label": "Iran"},
                },
                {
                    "id": "ioda-watch",
                    "collection_mode": "ioda",
                    "source_family": "internet_infrastructure",
                    "provider": "IODA",
                    "title": "BGP visibility drop in Sudan",
                    "observed_at": "2026-12-08T08:00:00Z",
                    "source_url": "https://ioda.inetintel.cc.gatech.edu/country/SD",
                    "geography": {"key": "country:SD", "label": "Sudan"},
                },
                {
                    "id": "low-old",
                    "collection_mode": "official",
                    "source_family": "official_advisory",
                    "provider": "FCDO",
                    "title": "Canada travel advice",
                    "observed_at": "2026-12-01T00:00:00Z",
                    "source_url": "https://www.gov.uk/foreign-travel-advice/canada",
                    "geography": {"key": "country:CA", "label": "Canada"},
                },
                {
                    "id": "low-new",
                    "collection_mode": "official",
                    "source_family": "official_advisory",
                    "provider": "FCDO",
                    "title": "Japan travel advice",
                    "observed_at": "2026-12-08T10:00:00Z",
                    "source_url": "https://www.gov.uk/foreign-travel-advice/japan",
                    "geography": {"key": "country:JP", "label": "Japan"},
                },
            ]
        }
        series = {
            "series": [
                {
                    "id": "ds-1",
                    "title": "Port throughput anomaly",
                    "last_observed_at": "2026-12-08T11:00:00Z",
                    "providers": ["Singapore MPA"],
                    "sources": [{"source_url": "https://www.mpa.gov.sg/"}],
                    "descriptive_metric": {"series": "sg-mpa:port", "robust_deviation_score": 2.4, "current_measured_value": 120, "unit": "vessels"},
                }
            ]
        }
        events = _build_globe_events(
            registry=registry,
            descriptive_series=series,
            friction={},
            country_centers=centers,
            render_time=dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc),
        )
        by_id = {e["id"]: e for e in events}
        self.assertEqual(by_id["off-high"]["severity"], "high")
        self.assertEqual(by_id["off-high"]["tier_label"], "Escalation")
        self.assertEqual(by_id["ioda-watch"]["severity"], "watch")
        self.assertEqual(by_id["ds-1"]["severity"], "watch")
        self.assertEqual(by_id["low-new"]["severity"], "low")
        self.assertEqual(by_id["low-new"]["tier_label"], "Other signals")
        lows = [e["id"] for e in events if e["severity"] == "low"]
        self.assertEqual(lows, ["low-new", "low-old"])

    def test_globe_events_promote_convergence_and_extreme_signals_to_active_critical(self):
        import datetime as dt
        from dashboard.build_atlas import _build_globe_events, _country_centroids

        centers = _country_centroids()
        registry = {
            "records": [
                {
                    "id": "off-conv",
                    "collection_mode": "official",
                    "source_family": "protective_notice",
                    "provider": "State Dept",
                    "title": "Sudan - Level 4: Do Not Travel",
                    "observed_at": "2026-12-08T10:00:00Z",
                    "source_url": "https://travel.state.gov/sd",
                },
                {
                    "id": "ioda-conv",
                    "collection_mode": "ioda",
                    "source_family": "internet_reachability",
                    "provider": "IODA",
                    "title": "IODA detected connectivity anomaly: country SD",
                    "observed_at": "2026-12-08T11:00:00Z",
                    "source_url": "https://ioda.inetintel.cc.gatech.edu/country/SD",
                    "geography": {"key": "country:SD", "label": "SD"},
                },
                {
                    "id": "usgs-m7",
                    "collection_mode": "usgs",
                    "source_family": "environmental_context",
                    "provider": "USGS",
                    "title": "M 7.2 - Offshore",
                    "observed_at": "2026-12-08T11:30:00Z",
                    "source_url": "https://earthquake.usgs.gov/earthquakes/eventpage/test",
                    "geography": {"latitude": 12.3, "longitude": 145.6},
                    "source_measurement": {"value": 7.2},
                },
            ]
        }
        events = _build_globe_events(
            registry=registry,
            descriptive_series={},
            friction={},
            country_centers=centers,
            render_time=dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc),
        )
        by_id = {e["id"]: e for e in events}
        self.assertEqual(by_id["convergence:sudan"]["severity"], "active")
        self.assertEqual(by_id["convergence:sudan"]["tier_label"], "Active")
        self.assertEqual(by_id["usgs-m7"]["severity"], "critical")
        self.assertEqual(by_id["usgs-m7"]["tier_label"], "Critical")

    def test_30d_history_merge_preserves_multiday_corridors_and_balanced_budget(self):
        import datetime as dt
        from dashboard.build_atlas import (
            _build_globe_events, _country_centroids, _merge_registry_with_30d_history,
        )

        render_time = dt.datetime(2027, 1, 1, 12, 0, tzinfo=dt.timezone.utc)
        centers = _country_centroids()
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "observations"
            hist = state / "history" / "behavioral_registry"
            hist.mkdir(parents=True)
            # Older in-window delta (45 days ago -> included inside 90d window) + noisy current-day delta.
            (hist / "20261117T120000Z-old.json").write_text(json.dumps({
                "new_records": [
                    {
                        "id": "beh:gpsjam:nov17a", "collection_mode": "gpsjam", "source_family": "gnss_interference",
                        "provider": "gpsjam", "title": "GPSJam corridor 45d ago",
                        "observed_at": "2026-11-17T12:00:00Z",
                        "geography": {"latitude": 44.0, "longitude": 34.0},
                        "source_measurement": {"corridor_id": "black_sea", "value": 9.0, "bad_aircraft": 300},
                    },
                    {
                        "id": "beh:gpsjam:nov17b", "collection_mode": "gpsjam", "source_family": "gnss_interference",
                        "provider": "gpsjam", "title": "GPSJam corridor 45d duplicate same day",
                        "observed_at": "2026-11-17T18:00:00Z",
                        "geography": {"latitude": 44.0, "longitude": 34.0},
                        "source_measurement": {"corridor_id": "black_sea", "value": 8.0, "bad_aircraft": 260},
                    },
                ]
            }))
            # Outside 90-day window: must be skipped.
            (hist / "20260915T120000Z-stale.json").write_text(json.dumps({
                "new_records": [{
                    "id": "beh:stale", "collection_mode": "usgs", "source_family": "environmental_context",
                    "provider": "usgs", "title": "Too old quake", "observed_at": "2026-09-15T12:00:00Z",
                    "geography": {"latitude": 10.0, "longitude": 20.0},
                }]
            }))
            latest_records = [{
                "id": f"beh:gpsjam:today:{i}", "collection_mode": "gpsjam", "source_family": "gnss_interference",
                "provider": "gpsjam", "title": f"Today corridor {i}",
                "observed_at": "2027-01-01T11:00:00Z",
                "geography": {"latitude": 20.0 + i * 0.1, "longitude": 40.0 + i * 0.1},
                "source_measurement": {"corridor_id": "black_sea" if i == 0 else f"cor_{i}", "value": 5.0, "bad_aircraft": 80},
            } for i in range(90)]
            merged = _merge_registry_with_30d_history({"records": latest_records}, state, render_time)
            events = _build_globe_events(
                registry=merged, descriptive_series={}, friction={},
                country_centers=centers, render_time=render_time,
            )
            days = {e["observed_at"][:10] for e in events if e.get("observed_at")}
            self.assertIn("2026-11-17", days)
            self.assertIn("2027-01-01", days)
            self.assertNotIn("2026-09-15", days)
            nov17 = [e for e in events if str(e.get("observed_at", "")).startswith("2026-11-17")]
            self.assertEqual(len(nov17), 1)
            self.assertLessEqual(len([e for e in events if str(e.get("observed_at", "")).startswith("2027-01-01")]), 75)

    def test_polish_globe_events_removes_jargon_and_acronyms(self):
        from dashboard.build_atlas import _polish_globe_events

        sample = [
            {"id": "1", "title": "Singapore MPA 2026-11 Tug vessel arrivals (>75 GT)", "provider": "sg_mpa", "category": "Matched-cohort sensor"},
            {"id": "2", "title": "BMKG earthquake M7.2 · 43 km BaratLaut MALUKUBRTDAYA", "provider": "bmkg_quake", "category": "environmental context"},
            {"id": "3", "title": "OONI RU signal probe anomaly 92.6% (13331/14395)", "provider": "ooni", "category": "information controls"},
            {"id": "4", "title": "IODA detected connectivity anomaly: country NG", "provider": "ioda", "category": "internet reachability"},
            {"id": "5", "title": "ECB FX USD/PHP +0.54% on 2026-12-28 (+3.51σ) — Philippines", "provider": "fx_stress", "category": "currency stress"},
            {"id": "6", "title": "Russia (60.7, 31.3): GPS interference — 29.1% of flights affected (41 areas)", "provider": "gpsjam", "category": "gnss interference"},
        ]
        polished = _polish_globe_events(sample)
        self.assertEqual(polished[0]["title"], "Singapore: Unusual tug vessel arrivals")
        self.assertEqual(polished[1]["title"], "Indonesia: Magnitude 7.2 earthquake")
        self.assertEqual(polished[2]["title"], "Russia: Signal app blocking (92.6% disrupted)")
        self.assertEqual(polished[3]["title"], "Nigeria: Internet outage detected")
        self.assertEqual(polished[4]["title"], "Philippines: Unusual currency move (+0.54%)")
        self.assertEqual(polished[5]["title"], "Russia: Flight GPS interference (29.1% affected)")
        for item in polished:
            for bad in ("MPA", "BMKG", "OONI", "IODA", "ECB FX", "GPSJam", "Multi-signal escalation"):
                self.assertNotIn(bad, item["title"])
                self.assertNotIn(bad, item["category"])

    def test_multi_country_leads_plotted_across_countries_with_shared_story_id(self):
        from dashboard.analyst_intake import store_batch

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            site = base / "site"
            state = base / "state"
            site.mkdir()
            (site / "index.html").write_text("<html>Classic</html>")
            (site / "hotspots.json").write_text(json.dumps({
                "asof": "2026-11-12",
                "hotspots": [
                    {
                        "id": "gdelt_BILAT_SAU_YEM",
                        "name": "Saudi Arabia–Yemen",
                        "scope": "Algorithmic lead",
                        "summary": "Houthi strikes targeting Saudi facilities.",
                        "asof": "2026-11-12",
                        "sample_article_urls": ["https://reuters.com/world/sa-yem"],
                    },
                    {
                        "id": "gdelt_BILAT_FOO_BAR",
                        "name": "Unlocated synthetic",
                        "scope": "Algorithmic lead",
                        "summary": "No real country.",
                        "asof": "2026-11-12",
                    },
                ],
            }))
            obs = [
                {
                    "observation_id": "fr-ir-cyber-01",
                    "case_id": None,
                    "published_at": "2026-11-09T12:00:00Z",
                    "source_url": "https://reuters.com/world/france-iran-cyber",
                    "publisher": "Reuters",
                    "title": "France publicly attributes October refrigeration cyber sabotage to Iranian-linked unit",
                    "summary": "French authorities blamed an Iranian unit.",
                    "evidence_class": "source_observation",
                    "confidence": "high",
                    "information_root": "reuters-fr-ir",
                    "independently_confirmed": False,
                },
                {
                    "observation_id": "synthetic-unloc-01",
                    "case_id": "synthetic_unlocated",
                    "published_at": "2026-11-10T12:00:00Z",
                    "source_url": "https://example.org/unloc",
                    "publisher": "Synthetic",
                    "title": "Global shipping abstract baseline notice",
                    "summary": "Synthetic unlocated item.",
                    "evidence_class": "source_observation",
                    "confidence": "low",
                    "information_root": "syn-unloc",
                    "independently_confirmed": False,
                },
            ]
            store_batch(
                state,
                {
                    "schema_version": 1,
                    "run_id": "test-multicountry-01",
                    "collector": "six_hour_signal",
                    "status": "completed",
                    "collected_at": "2026-11-12T12:00:00Z",
                    "observations": obs,
                },
                clock=dt.datetime(2026, 11, 12, 18, 0, tzinfo=dt.timezone.utc),
            )
            payload = generate(site, generated="2026-11-12T18:00:00+00:00", state_dir=state)
            fr_ir_pins = [e for e in payload["globe_events"] if e.get("story_id") == "analyst:fr-ir-cyber-01"]
            self.assertEqual(len(fr_ir_pins), 2)
            self.assertEqual(set(fr_ir_pins[0]["linked_countries"]), {"France", "Iran"})
            self.assertNotEqual(fr_ir_pins[0]["lat"], fr_ir_pins[1]["lat"])

            sa_yem_pins = [e for e in payload["globe_events"] if e.get("story_id") == "gdelt:gdelt_BILAT_SAU_YEM"]
            self.assertEqual(len(sa_yem_pins), 2)
            self.assertEqual(set(sa_yem_pins[0]["linked_countries"]), {"Saudi Arabia", "Yemen"})

            # Resolved France-Iran and Saudi-Yemen leads leave unlocated buckets; synthetic stays unlocated.
            self.assertEqual(len(payload["unlocated_analyst_leads"]), 1)
            self.assertEqual(payload["algorithmic_unlocated_count"], 1)

if __name__=="__main__":
    unittest.main()
