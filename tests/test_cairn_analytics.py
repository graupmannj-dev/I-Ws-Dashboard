"""Unit tests for CAIRN analytical enhancements: attribution, backtesting, falsification, and trends."""

from pathlib import Path
import unittest

from dashboard.cairn_analytics import build_backtest_timeline, build_trend_series
from dashboard.hypothesis_evidence import attach_provisional_balance
from dashboard.pre_news_synthesis import build as build_pre_news


REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"


class TestCairnAnalytics(unittest.TestCase):
    def test_backtest_timeline_retrospective_and_episodes(self):
        result = build_backtest_timeline(DATA_DIR)
        self.assertTrue(result["retrospective_only"])
        self.assertFalse(result["skill_claimed"])
        self.assertTrue(len(result["episodes"]) >= 1)
        ep = result["episodes"][0]
        self.assertIn("steps", ep)
        self.assertTrue(len(ep["steps"]) >= 3)
        offsets = [s["offset"] for s in ep["steps"]]
        self.assertIn("T0", offsets)

    def test_trend_series_windows_and_global_points(self):
        result = build_trend_series(DATA_DIR)
        self.assertEqual(result["windows_supported"], [30, 60, 90])
        self.assertTrue(len(result["global_series"]) >= 2)
        for series in result["global_series"]:
            self.assertIn("points", series)
            if len(series["points"]) >= 2:
                self.assertIn("date", series["points"][0])
                self.assertIn("value", series["points"][0])

    def test_case_confidence_and_falsification_attached(self):
        from dashboard.hypothesis_evidence import build
        from tests.test_hypothesis_evidence import STAMP, dossier, reviews

        d = dossier("taiwan")
        d["signals"] = [
            {
                "date": "2026-12-08",
                "title": "Routine port schedule normal",
                "assessment": "Counter indicator: routine trade flow",
                "source": "Taiwan MPA",
                "category": "Maritime",
                "root": "taiwan_mpa_a",
                "url": "https://example.org/notice",
            }
        ]
        registry = {
            "records": [
                {
                    "id": "off-tw-1",
                    "collection_mode": "official",
                    "source_family": "official_advisory",
                    "provider": "US State Department",
                    "title": "Taiwan - Level 4: Do Not Travel due to security escalation",
                    "source_url": "https://travel.state.gov/taiwan",
                    "observed_at": "2026-12-08T10:00:00Z",
                    "geography": {"key": "country:TW", "label": "Taiwan"},
                }
            ]
        }
        views = build([d], {}, {"official": {"status": "current", "checked_at": STAMP}}, reviews([]), STAMP)
        updated = attach_provisional_balance(views, [d], registry=registry)
        case = updated["hypotheses"][0]
        cf = case.get("confidence_and_falsification")
        self.assertIsInstance(cf, dict)
        self.assertIn("confidence_tier", cf)
        self.assertIn("falsification_criteria", cf)
        self.assertFalse(cf.get("probability_claimed", True))
        sup_text = " ".join(cf.get("supporting_summary", [])) if isinstance(cf.get("supporting_summary"), list) else str(cf.get("supporting_summary", ""))
        ctr_text = " ".join(cf.get("contradicting_summary", [])) if isinstance(cf.get("contradicting_summary"), list) else str(cf.get("contradicting_summary", ""))
        self.assertIn("Do Not Travel", sup_text)
        self.assertIn("Routine port schedule normal", ctr_text)

    def test_pre_news_synthesis_includes_confidence_and_falsification(self):
        synth = build_pre_news(
            collected={"hotspots": []},
            gdelt_trends={"cases": {}},
            registry={"source_health": {}, "records": []},
            descriptive_series={},
            watchlist={},
            globe_events=[
                {
                    "id": "convergence:venezuela",
                    "title": "Venezuela: Multi-stream active warning",
                    "severity": "active",
                    "tier_label": "Active",
                    "category": "Multi-source convergence (unreviewed)",
                    "provider": "IODA + FAA",
                    "lat": 6.42,
                    "lon": -66.58,
                    "url": "https://ioda.inetintel.cc.gatech.edu/country/VE",
                    "detail": "Connectivity and airspace anomalies",
                    "coordinate_precision": "Source-declared country centroid",
                }
            ],
            country_centers={"venezuela": (6.42, -66.58)},
            generated_at="2026-12-09T12:00:00Z",
        )
        ehs = synth.get("emergent_hypotheses", [])
        self.assertTrue(len(ehs) >= 1)
        eh = ehs[0]
        self.assertTrue(bool(eh.get("confidence_tier")))
        self.assertTrue(bool(eh.get("falsification_criteria")))

    def test_bulk_initial_official_advisories_demoted_to_baseline_low(self):
        import datetime as dt
        from dashboard.build_atlas import _build_globe_events, _country_centroids

        centers = _country_centroids()
        # 26 Level-4 official advisories on one historical bulk ingest date (2026-11-11)
        bulk_records = [
            {
                "id": f"beh:{idx}",
                "collection_mode": "official",
                "source_family": "protective_notice",
                "provider": "State Dept",
                "title": f"{country} - Level 4: Do Not Travel",
                "first_observed_at": "2026-11-11T10:00:00Z",
                "source_url": "https://travel.state.gov/",
            }
            for idx, country in enumerate(
                ["Afghanistan", "Belarus", "Burkina Faso", "Central African Republic",
                 "Chad", "Egypt", "Haiti", "Iran", "Iraq", "Lebanon", "Libya", "Mali",
                 "Myanmar", "Niger", "North Korea", "Russia", "Somalia", "South Sudan",
                 "Sudan", "Syria", "Ukraine", "Venezuela", "Yemen", "Poland", "Germany", "France"]
            )
        ]
        # Plus 1 genuinely new Level-4 advisory on 2026-12-09
        bulk_records.append({
            "id": "fresh-level4",
            "collection_mode": "official",
            "source_family": "protective_notice",
            "provider": "State Dept",
            "title": "Iran - Level 4: Do Not Travel",
            "first_observed_at": "2026-12-09T12:00:00Z",
            "source_url": "https://travel.state.gov/ir",
        })
        events = _build_globe_events(
            registry={"records": bulk_records},
            descriptive_series={},
            friction={},
            country_centers=centers,
            render_time=dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc),
        )
        nov11 = [e for e in events if str(e.get("observed_at", "")).startswith("2026-11-11")]
        self.assertTrue(len(nov11) >= 20)
        self.assertTrue(all(e["severity"] == "low" for e in nov11))
        fresh_ev = next(e for e in events if e["id"] == "fresh-level4")
        self.assertEqual(fresh_ev["severity"], "high")

    def test_event_bluf_and_promote_emergent_hypotheses(self):
        from dashboard.hypothesis_evidence import promote_emergent_hypotheses

        views = {"hypotheses": [{"id": "base", "title": "Base case", "hypothesis": "Base risk", "families": [], "balance": {"direction": "not_assessed", "signed_ordinal_balance": None}}]}
        synth = {
            "generated_at": "2026-12-10T18:00:00Z",
            "emergent_hypotheses": [
                {
                    "id": "emergent:iran",
                    "title": "Iran — Active Irregular Cluster",
                    "tier_label": "Active",
                    "hypothesis_primary": "AIS vessel delays and Voidly blocking spikes in Iran indicate active disruption.",
                    "hypothesis_alternative": "Localized technical outage or seasonal variance.",
                    "event_bluf": "AIS vessel delays and Voidly blocking spikes in Iran indicate active disruption. However, unremarkable GDELT media share leaves localized technical outage or seasonal variance plausible.",
                    "confidence_tier": "Moderate provisional",
                    "falsification_criteria": "72h return to baseline.",
                    "supporting_items": [{"title": "Voidly Censorship Index score 68/100", "origin": "voidly", "source_url": "https://voidly.ai/", "reason": "Blocked Signal"}],
                    "contradicting_items": [{"title": "GDELT baseline unremarkable", "origin": "GDELT", "source_url": "https://data.gdeltproject.org/", "reason": "No media surge"}],
                    "provisional_balance": {"direction": "mixed", "score": 0.0, "support_count": 1, "contradict_count": 1},
                }
            ],
        }
        promote_emergent_hypotheses(views, synth, generated_at="2026-12-10T18:00:00Z")
        self.assertEqual(views["hypothesis_count"], 2)
        self.assertEqual(views["dynamic_hypothesis_count"], 1)
        dyn = views["hypotheses"][1]
        self.assertEqual(dyn["origin"], "dynamic_emergent")
        self.assertIn("Voidly blocking spikes", dyn["event_bluf"])
        self.assertIsNone(dyn["balance"]["signed_ordinal_balance"])
        self.assertEqual(len(dyn["families"]), 2)
        self.assertIn("scale_10", dyn["provisional_balance"])
        self.assertEqual(len(dyn["provisional_balance"]["supporting_items"]), 1)

    def test_nuanced_scale_10_prevents_two_signal_snap_and_damps_shared_lineage(self):
        from dashboard.evidence_scoring import compute_weighted_balance

        # Two OONI-lineage alerts should NOT snap to +10.0, and shared lineage damps the second one.
        two_ooni = [
            {"title": "OONI Telegram spike in Iran", "origin": "Live feed (ooni)", "source_url": "https://ooni.org/1"},
            {"title": "Voidly Censorship Index Iran 78/100", "origin": "Live feed (voidly_censorship)", "source_url": "https://voidly.ai/1"},
        ]
        res_two = compute_weighted_balance(two_ooni, [], country_hint="iran")
        self.assertGreater(res_two["scale_10"], 0.0)
        self.assertLess(res_two["scale_10"], 3.5)
        self.assertEqual(res_two["independent_lineage_count"], 1)

        # Adding distinct independent streams (GPSJam + OSINT + Official + Phantom) climbs proportionally further.
        multi_stream = two_ooni + [
            {"title": "GPSJam Hormuz 13% bad aircraft", "origin": "Live feed (gpsjam)", "source_url": "https://gpsjam.org/1"},
            {"title": "Telegram/Bluesky maritime disruption cluster", "origin": "Social OSINT (bluesky, telegram; 3 claims)", "source_url": "https://bsky.app/1"},
            {"title": "Level 4 travel advisory", "origin": "Live feed (official)", "source_url": "https://travel.state.gov/1"},
            {"title": "Restricted airspace crossing", "origin": "Live feed (phantom_airspace)", "source_url": "https://phantom.labs.jamessawyer.co.uk/1"},
        ]
        res_multi = compute_weighted_balance(multi_stream, [], country_hint="iran")
        self.assertGreater(res_multi["scale_10"], res_two["scale_10"] + 2.0)
        self.assertLess(res_multi["scale_10"], 9.0)
        self.assertGreaterEqual(res_multi["independent_lineage_count"], 4)

    def test_all_collected_modes_reach_hypothesis_provisional_balance(self):
        from dashboard.hypothesis_evidence import attach_provisional_balance, build

        d = {
            "id": "taiwan",
            "title": "Taiwan Strait",
            "hypothesis": "Escalation around Taiwan",
            "alternatives": ["Routine exercise or natural disruption"],
            "signals": [],
        }
        registry = {
            "source_health": {
                "ris_bgp": {"status": "current_partial"},
                "phantom_airspace": {"status": "current_partial"},
                "voidly_censorship": {"status": "current_partial"},
                "usgs": {"status": "current"},
            },
            "records": [
                {
                    "id": "bgp-1", "collection_mode": "ris_bgp",
                    "title": "RIPE RIS sampled BGP announcements: AS4134 (85000 updates)",
                    "source_url": "https://stat.ripe.net/AS4134",
                    "source_measurement": {"value": 85000, "registered_network_country_hint": "CN"},
                    "geography": {"key": "asn:4134"},
                },
                {
                    "id": "ph-1", "collection_mode": "phantom_airspace",
                    "title": "Restricted airspace crossing: MIL12 in Taipei Restricted Zone",
                    "source_url": "https://phantom.labs.jamessawyer.co.uk/",
                    "geography": {"key": "airspace:tw", "latitude": 24.5, "longitude": 120.5},
                },
                {
                    "id": "eq-1", "collection_mode": "usgs", "source_family": "environmental_context",
                    "title": "M5.9 earthquake offshore Hualien",
                    "source_url": "https://earthquake.usgs.gov/1",
                    "geography": {"key": "country:TW", "label": "Taiwan"},
                },
            ],
        }
        social = {
            "clusters": [{
                "id": "sc-tw", "country": "taiwan", "headline": "Naval & air activity spike off Taiwan",
                "lead_url": "https://bsky.app/profile/test", "platforms": ["bluesky", "telegram"],
                "platform_count": 2, "independent_claims_count": 3, "raw_mentions_collapsed": 5,
            }]
        }
        page_diffs = {
            "events": [{"id": "imo_briefings", "title": "IMO Maritime Media Briefings", "status": "changed", "url": "https://www.imo.org/brief"}]
        }
        views = build([d], {}, registry["source_health"], {"schema": "cairn.hypothesis-reviews.v1", "reviews": []}, "2026-12-10T18:00:00Z")
        attach_provisional_balance(
            views, [d], registry=registry, social_clusters=social, page_diffs=page_diffs,
            country_centers={"taiwan": (23.7, 121.0)},
        )
        pb = views["hypotheses"][0]["provisional_balance"]
        sup_origins = " | ".join(x["origin"] for x in pb["supporting_items"])
        ctr_origins = " | ".join(x["origin"] for x in pb["contradicting_items"])
        self.assertIn("phantom_airspace", sup_origins)
        self.assertIn("ris_bgp", sup_origins)
        self.assertIn("Social OSINT", sup_origins)
        self.assertIn("Page diff", sup_origins)
        self.assertIn("usgs", ctr_origins)
        self.assertIsNotNone(pb["scale_10"])


if __name__ == "__main__":
    unittest.main()
