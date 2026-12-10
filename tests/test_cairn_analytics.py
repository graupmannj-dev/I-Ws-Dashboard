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


if __name__ == "__main__":
    unittest.main()
