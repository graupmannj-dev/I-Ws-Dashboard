import datetime as dt
import json
import hashlib
from pathlib import Path
import tempfile
import unittest

from dashboard.aggregate_comparison_history import build, REPORT_SCHEMA, SNAPSHOT_SCHEMA

NOW = dt.datetime(2026, 12, 5, 20, tzinfo=dt.timezone.utc)


def write(root, when, period="2026-11", value=120, score=1.349, missing=False):
    report = {"schema": REPORT_SCHEMA, "generated_at": when.isoformat(),
              "warnings_approved": 0, "probability_of_conflict": None,
              "series": [] if missing else [{
                  "mode": "sg_mpa", "series": "sg-mpa:Fixture", "unit": "arrivals_over_75_gt",
                  "current_period": period, "current_measured_value": value,
                  "robust_deviation_score": score, "historical_median": 100,
                  "median_absolute_deviation": 10, "independent_comparable_periods": 4,
                  "status": "descriptive_matched_cohort", "collector_current": True,
                  "latest_source_fresh_enough": True, "warning_approved": False,
                  "directional_hypothesis_evidence": None, "calibrated_conflict_risk": None}]}
    payload = {"schema": SNAPSHOT_SCHEMA, "generated_at": when.isoformat(), "report": report,
               "report_sha256": hashlib.sha256(json.dumps(report, sort_keys=True,
                   separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()}
    folder = Path(root)/"history"/"metric_cohort_baselines"/when.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/(when.strftime("%Y%m%dT%H%M%S%fZ")+".json")
    path.write_text(json.dumps(payload))
    return path


class AggregateHistoryTests(unittest.TestCase):
    def test_repeat_and_missing_and_new_period(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, NOW-dt.timedelta(hours=9), period="2026-10")
            write(root, NOW-dt.timedelta(hours=6), period="2026-10")
            write(root, NOW-dt.timedelta(hours=3), missing=True)
            write(root, NOW, period="2026-11", value=80, score=-1.349)
            history = build(root, NOW)
            self.assertEqual(history["snapshot_count"], 4)
            points = history["series"][0]["points"]
            self.assertEqual([x["new_period"] for x in points], [True, False, False, True])
            self.assertEqual([x["score"] for x in points], [1.349, 1.349, None, -1.349])
            self.assertEqual(history["warnings_approved"], 0)

    def test_corrupt_future_old_and_invalid_score(self):
        with tempfile.TemporaryDirectory() as root:
            bad = write(root, NOW-dt.timedelta(hours=3))
            obj = json.loads(bad.read_text())
            obj["report"]["series"][0]["current_measured_value"] = 900
            bad.write_text(json.dumps(obj))
            write(root, NOW+dt.timedelta(hours=1))
            write(root, NOW-dt.timedelta(days=15))
            write(root, NOW, score=900)
            history = build(root, NOW)
            self.assertEqual(history["invalid_snapshot_count"], 2)
            self.assertEqual(history["snapshot_count"], 1)
            self.assertIsNone(history["series"][0]["points"][0]["score"])

    def test_noncanonical_and_future_source_periods_are_unavailable(self):
        for period in ("2026-9", "2026-13", "", "2027-01"):
            with self.subTest(period=period), tempfile.TemporaryDirectory() as root:
                write(root, NOW, period=period)
                result = build(root, NOW)
                self.assertEqual(result["snapshot_count"], 1)
                point = result["series"][0]["points"][0]
                self.assertEqual(point["status"], "unavailable")
                self.assertIsNone(point["period"])
                self.assertIsNone(point["score"])
                self.assertFalse(point["new_period"])

    def test_return_to_previously_seen_period_is_not_new(self):
        with tempfile.TemporaryDirectory() as root:
            write(root, NOW-dt.timedelta(hours=6), period="2026-10")
            write(root, NOW-dt.timedelta(hours=3), period="2026-11")
            write(root, NOW, period="2026-10")
            points = build(root, NOW)["series"][0]["points"]
            self.assertEqual([x["new_period"] for x in points], [True, True, False])

    def test_invalid_only_distinct_from_no_retention(self):
        with tempfile.TemporaryDirectory() as root:
            path = write(root, NOW)
            path.write_text("{}")
            result = build(root, NOW)
            self.assertEqual(result["status"], "invalid_history")
            self.assertEqual(result["snapshot_count"], 0)
            self.assertEqual(result["invalid_snapshot_count"], 1)
            self.assertEqual(result["series"], [])

    def test_malformed_filename_is_not_absent_history(self):
        with tempfile.TemporaryDirectory() as root:
            path = write(root, NOW)
            path.rename(path.parent / "malformed.json")
            result = build(root, NOW)
            self.assertEqual(result["status"], "invalid_history")
            self.assertEqual(result["snapshot_count"], 0)
            self.assertEqual(result["invalid_snapshot_count"], 1)

    def test_malformed_filename_preserves_valid_receipts(self):
        with tempfile.TemporaryDirectory() as root:
            path = write(root, NOW)
            (path.parent / "malformed.json").write_text("{}")
            (path.parent / "README.txt").write_text("not a receipt")
            result = build(root, NOW)
            self.assertEqual(result["status"], "available")
            self.assertEqual(result["snapshot_count"], 1)
            self.assertEqual(result["invalid_snapshot_count"], 1)
            self.assertFalse(result["snapshot_limit_reached"])
            self.assertEqual(result["series"][0]["points"][0]["score"], 1.349)

    def test_no_history_is_unknown(self):
        with tempfile.TemporaryDirectory() as root:
            history = build(root, NOW)
            self.assertEqual(history["status"], "not_yet_retained")
            self.assertEqual(history["series"], [])


if __name__ == "__main__":
    unittest.main()
