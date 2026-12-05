import datetime as dt
import unittest
from copy import deepcopy

from dashboard.family_descriptive_metrics import attach

NOW = dt.datetime(2026, 12, 5, 19, tzinfo=dt.timezone.utc)
AT = "2026-12-05T18:00:00Z"
ROW = {
    "id": "obs:1", "collection_mode": "ons_br",
    "event_at": "2026-12-04T03:00:00Z",
    "source_measurement": {
        "name": "verified_half_hour_global_load", "load_area_code": "N",
        "historical_verified_not_live": True, "unit": "MWmed", "value": 80,
    },
}
SERIES = {
    "mode": "ons_br", "series": "br-ons:N", "current_period": "2026-12-04T03:00Z",
    "unit": "MWmed", "status": "descriptive_matched_cohort",
    "collector_current": True, "latest_source_fresh_enough": True,
    "warning_approved": False, "current_measured_value": 80,
    "historical_median": 100, "median_absolute_deviation": 10,
    "independent_comparable_periods": 11, "robust_deviation_score": -1.349,
    "directional_hypothesis_evidence": None, "calibrated_conflict_risk": None,
}
REPORT = {
    "schema": "cairn.metric-cohort-baselines.v1",
    "status": "source_measurement_history_descriptive_only",
    "generated_at": AT, "warnings_approved": 0, "series": [SERIES],
}
HEALTH = {"ons_br": {"status": "current_partial", "checked_at": AT}}


class FamilyDescriptiveMetricsTests(unittest.TestCase):
    def setUp(self):
        self.family = {"sources": [deepcopy(ROW)],
                       "anomaly_metric": {"status": "not_calibrated", "z_score": None}}
        self.report = deepcopy(REPORT)
        self.health = deepcopy(HEALTH)

    def apply(self):
        return attach([self.family], self.report, self.health, NOW)

    def test_exact_match_preserves_review_and_sigma_contract(self):
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 1)
        self.assertEqual(self.family["descriptive_metric"]["robust_deviation_score"], -1.349)
        self.assertEqual(self.family["descriptive_metric"]["source_health"], "current_partial")
        self.assertFalse(self.family["descriptive_metric"]["warning_approved"])
        self.assertIsNone(self.family["anomaly_metric"]["z_score"])

    def test_stale_report_and_source_health_remove_previous_annotation(self):
        self.apply()
        self.report["generated_at"] = "2026-12-01T00:00:00Z"
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 0)
        self.assertNotIn("descriptive_metric", self.family)
        self.report = deepcopy(REPORT)
        self.health["ons_br"]["status"] = "stale"
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 0)

    def test_mismatched_period_value_and_duplicate_rejected(self):
        self.report["series"][0]["current_period"] = "2026-12-03T03:00Z"
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 0)
        self.report = deepcopy(REPORT)
        self.report["series"][0]["current_measured_value"] = 90
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 0)
        self.report = deepcopy(REPORT)
        self.report["series"].append(deepcopy(SERIES))
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 0)

    def test_invalid_score_and_truncated_sources_rejected(self):
        self.report["series"][0]["robust_deviation_score"] = 0
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 0)
        self.report = deepcopy(REPORT)
        self.family["sources_truncated"] = True
        self.assertEqual(self.apply()["families_with_descriptive_comparison"], 0)

    def test_positive_zero_and_negative_are_distinct(self):
        for value, score in ((120, 1.349), (100, 0), (80, -1.349)):
            self.family["sources"][0]["source_measurement"]["value"] = value
            self.report["series"][0].update(current_measured_value=value,
                                              robust_deviation_score=score)
            self.assertEqual(self.apply()["families_with_descriptive_comparison"], 1)
            self.assertEqual(self.family["descriptive_metric"]["robust_deviation_score"], score)

if __name__ == "__main__":
    unittest.main()
