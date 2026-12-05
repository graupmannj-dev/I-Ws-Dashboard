import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest

from cairn_metric_baselines import retain_snapshot, SCHEMA as REPORT_SCHEMA
from scripts.audit_aggregate_retention import audit

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 5, 18, tzinfo=UTC)


def report(when, label="fixture"):
    return {"schema": REPORT_SCHEMA, "generated_at": when.isoformat(),
            "warnings_approved": 0, "probability_of_conflict": None,
            "series": [], "fixture": label}


def write_latest(state, value):
    path = state / "latest" / "metric_cohort_baselines.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class RetentionAuditTests(unittest.TestCase):
    def test_missing_does_not_create_any_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            self.assertEqual(audit(state, NOW)["status"], "latest_report_missing")
            write_latest(state, report(NOW))
            got = audit(state, NOW)
            self.assertEqual(got["status"], "latest_receipt_missing")
            self.assertEqual(got["valid_receipt_count_in_window"], 0)
            self.assertFalse((state / "history").exists())

    def test_valid_actual_receipts_and_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            retain_snapshot(state, report(NOW - dt.timedelta(hours=3)))
            current = report(NOW)
            retain_snapshot(state, current)
            write_latest(state, current)
            before = {p.relative_to(state): p.read_bytes() for p in state.rglob("*") if p.is_file()}
            got = audit(state, NOW)
            self.assertEqual(got["status"], "latest_receipt_verified")
            self.assertEqual(got["valid_receipt_count_in_window"], 2)
            self.assertTrue(got["latest_receipt_matches"])
            after = {p.relative_to(state): p.read_bytes() for p in state.rglob("*") if p.is_file()}
            self.assertEqual(before, after)

    def test_mismatch_at_same_generation_clock(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            retain_snapshot(state, report(NOW))
            write_latest(state, report(NOW, "different"))
            got = audit(state, NOW)
            self.assertEqual(got["status"], "latest_receipt_mismatch")
            self.assertFalse(got["latest_receipt_matches"])

    def test_damaged_older_receipt_is_disclosed(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            old = NOW - dt.timedelta(hours=3)
            retain_snapshot(state, report(old))
            path = state / "history" / "metric_cohort_baselines" / old.strftime("%Y-%m-%d") / (old.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
            path.write_text("{}", encoding="utf-8")
            retain_snapshot(state, report(NOW))
            write_latest(state, report(NOW))
            got = audit(state, NOW)
            self.assertTrue(got["latest_receipt_matches"])
            self.assertEqual(got["status"], "latest_matches_history_has_integrity_gaps")
            self.assertEqual(got["invalid_receipt_count_in_window"], 1)


if __name__ == "__main__":
    unittest.main()
