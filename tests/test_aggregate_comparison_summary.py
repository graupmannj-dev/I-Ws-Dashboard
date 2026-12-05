import unittest
from dashboard.aggregate_comparison_summary import build

def run(statuses, snapshots=2, missing=0, invalid=0, bounded=False):
    return build({"count_total":len(statuses)}, {"unavailable_count":missing},
                 {"entries":[{"status":s} for s in statuses]},
                 {"snapshot_count":snapshots,"invalid_snapshot_count":invalid,
                  "snapshot_limit_reached":bounded})

class AggregateSummaryTests(unittest.TestCase):
    def test_missing_history_not_zero_change(self):
        s=run(["no_prior_comparison"], snapshots=0)
        self.assertIsNone(s["new_source_period_count"])
        self.assertEqual(s["history_status"],"no_retained_history")

    def test_invalid_only_and_partial_history_are_explicit(self):
        x=run(["no_prior_comparison"], snapshots=0, invalid=2)
        self.assertEqual(x["history_status"], "invalid_retained_history")
        self.assertIsNone(x["new_source_period_count"])
        self.assertIn("2 invalid", x["summary"])
        x=run(["unchanged_comparison"], invalid=1, bounded=True)
        self.assertIn("History incomplete", x["summary"])
        self.assertEqual(x["history_status"],"history_integrity_gap")
        self.assertEqual(x["comparable_series_count"],0)
        self.assertIsNone(x["new_source_period_count"])
        self.assertIn("Published history is bounded", x["summary"])

    def test_inconsistent_change_cannot_imply_unretained_history(self):
        s=run(["new_measurement_period"], snapshots=0)
        self.assertEqual(s["history_status"],"no_retained_history")
        self.assertEqual(s["comparable_series_count"],0)
        self.assertIsNone(s["new_source_period_count"])

    def test_partial_comparability_and_revision(self):
        s=run(["new_measurement_period","unchanged_comparison",
               "same_period_baseline_recomputed","prior_unavailable"],missing=2)
        self.assertEqual(s["comparable_series_count"],3)
        self.assertEqual(s["new_source_period_count"],1)
        self.assertEqual(s["unresolved_current_count"],1)
        self.assertEqual(s["unavailable_series_count"],2)
        self.assertEqual(s["history_status"],"partially_comparable")
        self.assertEqual(s["warnings_approved"],0)

    def test_no_comparable_prior(self):
        s=run(["prior_unavailable","period_regression_or_invalid"])
        self.assertEqual(s["history_status"],"no_comparable_prior")
        self.assertIsNone(s["new_source_period_count"])

    def test_unchanged_is_measured_zero(self):
        s=run(["unchanged_comparison"])
        self.assertEqual(s["new_source_period_count"],0)
        self.assertEqual(s["history_status"],"comparable")

    def test_integrity_gap_remains_unresolved(self):
        x=run(["history_integrity_gap"])
        self.assertEqual(x["status_counts"]["history_integrity_gap"],1)
        self.assertEqual(x["comparable_series_count"],0)
        self.assertIsNone(x["new_source_period_count"])
