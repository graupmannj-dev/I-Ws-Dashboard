"""Unit tests for pre-news synthesis, GDELT claim checking, and emergent hypotheses."""
import unittest

from dashboard.pre_news_synthesis import SCHEMA, build


class PreNewsSynthesisTests(unittest.TestCase):
    def test_distinguishes_media_only_gdelt_surge_from_pre_media_convergence(self):
        collected = {
            "hotspots": [
                {
                    "id": "gdelt_BILAT_AUS_PAK",
                    "name": "AUS–Pakistan",
                    "scope": "Algorithmic lead",
                    "summary": "GDELT surge 45 vs 8.",
                    "metrics": {"recent": 45, "baseline": 8, "ratio": 5.2},
                    "sample_article_urls": ["https://example.org/news1"],
                }
            ]
        }
        registry = {
            "source_health": {
                "official": {"status": "current", "checked_at": "2026-12-09T10:00:00Z"},
                "ioda": {"status": "current", "checked_at": "2026-12-09T10:00:00Z"},
            },
            "records": [
                {
                    "id": "off-ve",
                    "collection_mode": "official",
                    "source_family": "protective_notice",
                    "provider": "US State Department",
                    "title": "Venezuela - Level 4: Do Not Travel",
                    "source_url": "https://travel.state.gov/ve",
                },
                {
                    "id": "ioda-ve",
                    "collection_mode": "ioda",
                    "source_family": "internet_reachability",
                    "provider": "IODA",
                    "title": "IODA detected connectivity anomaly: country VE",
                    "source_url": "https://ioda.inetintel.cc.gatech.edu/country/VE",
                    "geography": {"key": "country:VE", "label": "VE"},
                },
            ],
        }
        globe_events = [
            {
                "id": "convergence:venezuela",
                "title": "Venezuela: Multi-stream active warning & infrastructure/operational signal",
                "severity": "active",
                "tier_label": "Active",
                "category": "Multi-source convergence (unreviewed)",
                "provider": "State Dept + IODA",
                "lat": 6.42,
                "lon": -66.58,
                "url": "https://ioda.inetintel.cc.gatech.edu/country/VE",
                "detail": "Official + IODA convergence",
                "coordinate_precision": "Source-declared country centroid; NOT incident GPS",
            }
        ]
        result = build(
            collected=collected,
            gdelt_trends={"cases": {}},
            registry=registry,
            descriptive_series={},
            watchlist={},
            globe_events=globe_events,
            country_centers={"venezuela": (6.42, -66.58), "pakistan": (30.37, 69.34)},
            generated_at="2026-12-09T12:00:00Z",
        )
        self.assertEqual(result["schema"], SCHEMA)
        self.assertFalse(result["analyst_approved"])
        self.assertFalse(result["probability_claimed"])

        # GDELT AUS-Pakistan surge has zero supporting alt feeds -> flagged media_only_uncorroborated
        checks = {x["id"]: x for x in result["narrative_checks"]}
        self.assertEqual(checks["gdelt_BILAT_AUS_PAK"]["verdict"], "media_only_uncorroborated")
        self.assertLess(checks["gdelt_BILAT_AUS_PAK"]["provisional_balance"]["score"], 0)

        # Venezuela active convergence has no GDELT alert -> pre_news_divergence + emergent hypothesis
        self.assertTrue(any(d["country"] == "venezuela" for d in result["pre_news_divergences"]))
        em = {e["id"]: e for e in result["emergent_hypotheses"]}
        self.assertIn("emergent:venezuela", em)
        self.assertFalse(em["emergent:venezuela"]["analyst_approved"])
        self.assertGreater(em["emergent:venezuela"]["provisional_balance"]["score"], 0)
        self.assertIn("emergent:gdelt_BILAT_AUS_PAK", em)

    def test_standing_case_pre_media_alternative_lead_detected(self):
        gdelt_trends = {
            "cases": {
                "iran_gulf": {
                    "status": "measured",
                    "media_share_ratio": 0.62,
                    "recent_coded_records": 520,
                    "baseline_coded_records": 3164,
                }
            }
        }
        registry = {
            "source_health": {"official": {"status": "current", "checked_at": "2026-12-09T10:00:00Z"}},
            "records": [
                {
                    "id": "off-ir",
                    "collection_mode": "official",
                    "source_family": "protective_notice",
                    "provider": "US State Department",
                    "title": "Iran - Level 4: Do Not Travel",
                    "source_url": "https://travel.state.gov/ir",
                }
            ],
        }
        result = build(gdelt_trends=gdelt_trends, registry=registry, generated_at="2026-12-09T12:00:00Z")
        row = result["narrative_checks"][0]
        self.assertEqual(row["id"], "case:iran_gulf")
        self.assertEqual(row["verdict"], "pre_media_alternative_lead")


if __name__ == "__main__":
    unittest.main()
