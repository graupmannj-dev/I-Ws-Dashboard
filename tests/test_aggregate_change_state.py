import datetime as dt
import unittest
from dashboard.aggregate_change_state import describe, build, HISTORY_SCHEMA

NOW = dt.datetime(2026, 12, 5, 20, tzinfo=dt.timezone.utc)
METRIC = {"report_generated_at": NOW.isoformat(), "current_period": "2026-11",
          "robust_deviation_score": 1.5, "current_measured_value": 120,
          "series": "sg-mpa:Fixture", "unit": "arrivals_over_75_gt"}

def point(period="2026-10", score=-1.5, value=80, status="descriptive", hours=3):
    return {"computed_at": (NOW-dt.timedelta(hours=hours)).isoformat(),
            "period": period, "score": score, "value": value, "status": status}

class ChangeStateTests(unittest.TestCase):
    def test_new_period_signed_delta(self):
        x = describe(METRIC, [point()], "sg_mpa")
        self.assertEqual(x["status"], "new_measurement_period")
        self.assertEqual(x["score_delta"], 3)
        self.assertEqual(x["value_delta"], 40)
        self.assertEqual(len(x["points"]), 2)

    def test_same_period_revisions(self):
        for value, score, expected in [(120, 1.5, "unchanged_comparison"),
            (120, 1.1, "same_period_baseline_recomputed"),
            (115, 1.5, "same_period_value_revision")]:
            x = describe(METRIC, [point("2026-11", score, value)], "sg_mpa")
            self.assertEqual(x["status"], expected)
            self.assertIsNone(x["score_delta"])
            self.assertFalse(x["new_period"])

    def test_missing_gap_future_and_regression(self):
        self.assertEqual(describe(METRIC, [point(hours=0), point(hours=-1)], "sg_mpa")["status"],
                         "no_prior_comparison")
        self.assertEqual(describe(METRIC, [point(hours=6), point(status="unavailable")], "sg_mpa")["status"],
                         "prior_unavailable")
        self.assertEqual(describe(METRIC, [point("2026-12")], "sg_mpa")["status"],
                         "period_regression_or_invalid")

    def test_previously_retained_period_not_new(self):
        x = describe(METRIC, [point("2026-11", hours=6), point(hours=3)], "sg_mpa")
        self.assertEqual(x["status"], "previously_retained_period")
        self.assertFalse(x["new_period"])

    def test_shared_state_matches_card(self):
        cards = {"series":[{"id":"series:fixture","descriptive_metric":dict(METRIC),
                            "sources":[{"collection_mode":"sg_mpa"}]}]}
        history = {"schema":HISTORY_SCHEMA,"warnings_approved":0,"series":[
            {"mode":"sg_mpa","series":"sg-mpa:Fixture","unit":"arrivals_over_75_gt","points":[point()]}]}
        x = build(cards, history, NOW)
        self.assertEqual(x["new_period_count"], 1)
        self.assertEqual(x["entries"][0]["score_delta"], cards["series"][0]["descriptive_change"]["score_delta"])
        self.assertEqual(x["warnings_approved"], 0)

    def test_invalid_receipt_blocks_comparison_without_discarding_values(self):
        cards = {"series":[{"id":"series:fixture","descriptive_metric":dict(METRIC),
                            "sources":[{"collection_mode":"sg_mpa"}]}]}
        history = {"schema":HISTORY_SCHEMA,"warnings_approved":0,
                   "invalid_snapshot_count":1,"series":[
            {"mode":"sg_mpa","series":"sg-mpa:Fixture","unit":"arrivals_over_75_gt","points":[point()]}]}
        state = build(cards, history, NOW)
        receipt = cards["series"][0]["descriptive_change"]
        self.assertEqual(receipt["status"], "history_integrity_gap")
        self.assertIsNone(receipt["score_delta"])
        self.assertIsNone(receipt["value_delta"])
        self.assertIsNone(receipt["previous_period"])
        self.assertEqual(state["new_period_count"], 0)
        self.assertEqual(receipt["points"][-1]["score"], METRIC["robust_deviation_score"])
