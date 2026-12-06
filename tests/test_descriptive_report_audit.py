import json
from pathlib import Path
import tempfile
import unittest

from scripts.audit_descriptive_report import audit, audit_file, SCHEMA


def row(name="fixture", **overrides):
    return {
        "mode": "synthetic", "series": name, "unit": "units",
        "historical_unique_points_total": 12,
        "comparable_historical_points": 5,
        "independent_comparable_periods": 5,
        "status": "descriptive_matched_cohort",
        "current_measured_value": 100, "historical_median": 100,
        "median_absolute_deviation": 10,
        "robust_deviation_score": 0, "zero_mad_no_division": False,
        **overrides,
    }


def report(rows, **overrides):
    return {
        "schema": SCHEMA, "generated_at": "2026-12-05T12:00:00Z",
        "series": rows, "series_total": len(rows),
        "series_ready_for_descriptive_deviation": sum(
            r.get("robust_deviation_score") is not None for r in rows
        ),
        "series_with_matched_cohort": sum(
            r.get("status") == "descriptive_matched_cohort" for r in rows
        ),
        **overrides,
    }


class DescriptiveReportAuditTests(unittest.TestCase):
    def test_defined_zero_and_rounding(self):
        got = audit(report([row(), row("rounded", current_measured_value=120,
                                      robust_deviation_score=1.349)]))
        self.assertEqual(got["status"], "internally_consistent")
        self.assertEqual(got["formula_checks"], 2)
        self.assertLess(got["maximum_absolute_rounding_error"], .00051)

    def test_zero_dispersion_not_a_zero_deviation(self):
        got = audit(report([row(median_absolute_deviation=0,
                                robust_deviation_score=None,
                                zero_mad_no_division=True)]))
        self.assertEqual(got["status"], "no_defined_values_to_check")
        self.assertEqual(got["undefined_zero_dispersion"], 1)
        self.assertIsNone(got["maximum_absolute_rounding_error"])

    def test_unavailable_report_not_an_arithmetic_pass(self):
        got = audit(report([row(status="insufficient_or_incomplete_baseline",
                                historical_median=None,
                                median_absolute_deviation=None,
                                robust_deviation_score=None)]))
        self.assertEqual(got["status"], "no_defined_values_to_check")
        self.assertEqual(got["unavailable"], 1)

    def test_bad_formula_counts_and_identity(self):
        got = audit(report([row(robust_deviation_score=5),
                            row(independent_comparable_periods=6)],
                           series_total=3))
        self.assertEqual(got["status"], "invalid_report")
        for key in ("duplicate_identity", "denominator_order", "formula",
                    "reported_total_mismatch"):
            self.assertIn(key, got["errors"])

    def test_unavailable_numeric_score_rejected(self):
        got = audit(report([row(status="insufficient_or_incomplete_baseline")]))
        self.assertIn("unavailable_value_contract", got["errors"])

    def test_older_report_without_optional_count(self):
        data = report([row()])
        del data["series_with_matched_cohort"]
        self.assertEqual(audit(data)["status"], "internally_consistent")

    def test_file_fingerprint_and_no_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"
            path.write_text(json.dumps(report([row()])), encoding="utf-8")
            before = path.read_bytes()
            result = audit_file(path)
            self.assertEqual(len(result["file_sha256"]), 64)
            self.assertEqual(path.read_bytes(), before)

    def test_empty_and_malformed(self):
        self.assertEqual(audit(report([]))["status"], "no_defined_values_to_check")
        self.assertEqual(audit({"schema": SCHEMA, "series": []})["status"],
                         "invalid_report")
        self.assertEqual(audit(None)["status"], "invalid_report")


if __name__ == "__main__":
    unittest.main()
