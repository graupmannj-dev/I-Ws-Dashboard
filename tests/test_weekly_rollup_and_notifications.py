"""Unit tests for Sunday Weekly Roll-Up, RSS feed, and threshold email alert evaluator."""

from pathlib import Path
import tempfile
import unittest

from dashboard.weekly_rollup import (
    SCHEMA,
    build_weekly_rollup,
    render_email_html,
    render_email_text,
    render_rss_feed,
    write_rollup_outputs,
)
from scripts.send_cairn_notifications import evaluate_threshold_matches


class TestWeeklyRollupAndNotifications(unittest.TestCase):
    def _sample_inputs(self):
        atlas = {
            "globe_events": [
                {
                    "id": "ev:hormuz",
                    "title": "Strait of Hormuz transit anomaly",
                    "severity": "active",
                    "tier_label": "Active",
                    "category": "Maritime",
                    "provider": "Maritime Feed",
                    "observed_at": "2026-12-09T12:00:00Z",
                }
            ]
        }
        hv = {
            "hypotheses": [
                {
                    "id": "iran_gulf",
                    "title": "Iran / Persian Gulf escalation",
                    "hypothesis": "Elevated maritime friction in Strait of Hormuz",
                    "overview": "Vessel slowing and insurance premiums shifting.",
                    "provisional_balance": {"score": 0.65, "support_count": 3, "contradict_count": 1},
                    "confidence_and_falsification": {
                        "confidence_tier": "Moderate provisional",
                        "falsification_criteria": "Normal tanker speeds resume for 72h.",
                    },
                    "families": [{"title": "AIS tanker slowdown", "source_mechanism": "maritime ais"}],
                },
                {
                    "id": "taiwan",
                    "title": "Taiwan Strait baseline",
                    "hypothesis": "Routine seasonal sorties vs anomalous posture",
                    "overview": "Minimal net movement this week.",
                    "provisional_balance": {"score": 0.12, "support_count": 1, "contradict_count": 1},
                    "families": [{"title": "Routine NOTAM schedule", "source_mechanism": "aviation notam"}],
                },
            ],
            "pre_news_synthesis": {
                "emergent_hypotheses": [
                    {
                        "id": "emergent:ir",
                        "title": "Iran Gulf maritime cluster",
                        "tier": "active",
                        "tier_label": "Active",
                        "trigger_source": "AIS + Polymarket",
                        "hypothesis_primary": "Regional shipping friction increasing",
                    }
                ]
            },
            "trend_series": {
                "global_series": [
                    {
                        "id": "iran_mkt",
                        "label": "Iran strike market YES%",
                        "category": "Prediction market",
                        "unit": "%",
                        "points": [
                            {"date": "2026-12-02", "value": 18.0},
                            {"date": "2026-12-09", "value": 24.5},
                        ],
                    }
                ]
            },
        }
        return atlas, hv

    def test_weekly_rollup_calculates_deltas_and_renders_formats(self):
        atlas, hv = self._sample_inputs()
        rollup = build_weekly_rollup(atlas, hv, prior_scores={"iran_gulf": 0.25, "taiwan": 0.10})
        self.assertEqual(rollup["schema"], SCHEMA)
        self.assertFalse(rollup["analyst_approved"])
        self.assertTrue(len(rollup["biggest_developments"]) >= 2)
        iran_mover = next(m for m in rollup["hypothesis_movers"] if m["id"] == "iran_gulf")
        self.assertAlmostEqual(iran_mover["delta_score"], 0.40, places=2)
        self.assertIn("Middle East / Iran & Gulf", iran_mover["regions"])
        self.assertIn("Maritime & Chokepoints", iran_mover["topics"])

        text = render_email_text(rollup)
        html_out = render_email_html(rollup)
        rss = render_rss_feed(rollup)
        self.assertIn("Iran / Persian Gulf escalation", text)
        self.assertIn("Hypothesis Support Movement", html_out)
        self.assertIn("hypotheses.html?case=iran_gulf", html_out)
        self.assertNotIn("working evidence score", text.lower())
        self.assertNotIn("Emergent [", text)
        self.assertIn("CAIRN Sunday Weekly Roll-Up", html_out)
        self.assertIn('<rss version="2.0">', rss)

        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            write_rollup_outputs(site, atlas, hv, prior_scores={"iran_gulf": 0.25})
            self.assertTrue((site / "weekly_rollup.json").exists())
            self.assertTrue((site / "feed.xml").exists())

    def test_threshold_evaluator_respects_region_topic_and_threshold(self):
        atlas, hv = self._sample_inputs()
        rollup = build_weekly_rollup(atlas, hv, prior_scores={"iran_gulf": 0.25, "taiwan": 0.10})

        sub_match = {
            "email": "analyst@example.org",
            "regions": ["Middle East / Iran & Gulf"],
            "topics": ["Maritime & Chokepoints"],
            "threshold": 0.30,
        }
        hits = evaluate_threshold_matches(rollup, sub_match)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "iran_gulf")
        self.assertAlmostEqual(hits[0]["evaluated_delta"], 0.40, places=2)

        # Threshold above 0.40 or non-matching region must not trigger
        sub_high_thresh = {**sub_match, "threshold": 0.50}
        self.assertEqual(evaluate_threshold_matches(rollup, sub_high_thresh), [])

        sub_other_region = {**sub_match, "regions": ["Korean Peninsula"]}
        self.assertEqual(evaluate_threshold_matches(rollup, sub_other_region), [])

        # Custom Supabase user AORs match by country/keyword & 10-point alert_threshold
        sub_custom_aor = {
            "email": "aor@example.org",
            "regions": ["Korean Peninsula"],
            "topics": ["OSINT Social Radar"],
            "threshold": 0.90,
            "aors": [{
                "name": "Gulf Maritime Watch",
                "countries": ["iran"],
                "keywords": ["hormuz"],
                "alert_enabled": True,
                "alert_threshold": 2.5,
            }],
        }
        aor_hits = evaluate_threshold_matches(rollup, sub_custom_aor)
        self.assertEqual(len(aor_hits), 1)
        self.assertEqual(aor_hits[0]["id"], "iran_gulf")
        self.assertIn("Gulf Maritime Watch", aor_hits[0]["matched_aors"])


if __name__ == "__main__":
    unittest.main()
