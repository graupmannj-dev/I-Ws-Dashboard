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


if __name__ == "__main__":
    unittest.main()
