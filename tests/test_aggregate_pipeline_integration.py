"""Offline end-to-end checks for public monthly aggregate descriptive reports."""
import datetime as dt
from pathlib import Path
import tempfile
import unittest
from cairn_metric_baselines import measure_archive, retain_snapshot, ARCHIVE_SCHEMA
from dashboard.aggregate_comparison_history import build as history
from dashboard.family_descriptive_metrics import build_series
from dashboard.aggregate_change_state import build as changes
from dashboard.aggregate_series_availability import build as availability
from dashboard.aggregate_comparison_summary import build as summary

UTC = dt.timezone.utc
START = dt.datetime(2026, 12, 5, 12, tzinfo=UTC)


def row(year, month, value, first=START):
    period = f"{year}-{month:02}"
    return {"id": "fixture:" + period, "collection_mode": "sg_mpa",
            "first_observed_at": first.isoformat(),
            "source_family": "maritime_aggregate", "provider": "Synthetic fixture",
            "source_measurement": {"name": "monthly_vessel_arrivals_over_75_gt",
                                   "period": period, "vessel_type": "Fixture",
                                   "value": value, "not_live_tracking": True}}


class AggregatePipelineIntegrationTests(unittest.TestCase):
    def test_history_to_card_and_missing_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = [row(year, month, value)
                    for month in (10, 11)
                    for year, value in ((2023, 90), (2024, 100), (2025, 110))]
            oct_row = row(2026, 10, 80)
            nov_row = row(2026, 11, 120)
            first_id = None

            def cycle(i, observed, healthy=True):
                now = START + dt.timedelta(hours=3*i)
                health = {"sg_mpa": {"status": "current_partial" if healthy else "stale",
                                      "checked_at": now.isoformat()}}
                archive = {"schema": ARCHIVE_SCHEMA, "public_snapshot_truncated": False,
                           "records": base + observed}
                report = measure_archive(archive, health, now)
                retain_snapshot(Path(tmp), report)
                h = history(Path(tmp), now)
                current = build_series(observed, report, health, now)
                change = changes(current, h, now)
                self.assertEqual(h["snapshot_count"], i+1)
                self.assertEqual(change["warnings_approved"], 0)
                self.assertEqual(h["warnings_approved"], 0)
                gaps = availability(current, report, h)
                result = summary(current, gaps, change, h)
                self.assertEqual(result["available_series_count"], current["count_total"])
                self.assertEqual(result["unavailable_series_count"], gaps["unavailable_count"])
                self.assertEqual(result["retained_snapshot_count"], i+1)
                self.assertEqual(result["warnings_approved"], 0)
                if i == 1:
                    self.assertEqual(result["new_source_period_count"], 0)
                elif i == 2:
                    self.assertEqual(result["new_source_period_count"], 1)
                else:
                    self.assertIsNone(result["new_source_period_count"])
                if not healthy:
                    self.assertEqual(gaps["unavailable_count"], 1)
                    self.assertIsNone(gaps["series"][0]["descriptive_metric"]["robust_deviation_score"])
                return current, change, h

            current, change, h = cycle(0, [oct_row])
            self.assertEqual(current["count_total"], 1)
            first_id = current["series"][0]["id"]
            self.assertEqual(change["entries"][0]["status"], "no_prior_comparison")
            self.assertEqual(current["series"][0]["descriptive_metric"]["robust_deviation_score"], -1.349)

            current, change, h = cycle(1, [oct_row])
            self.assertEqual(current["series"][0]["id"], first_id)
            self.assertEqual(change["entries"][0]["status"], "unchanged_comparison")
            self.assertEqual(change["new_period_count"], 0)

            current, change, h = cycle(2, [oct_row, nov_row])
            card = current["series"][0]
            self.assertEqual(card["id"], first_id)
            self.assertEqual(card["descriptive_metric"]["robust_deviation_score"], 1.349)
            self.assertEqual(change["entries"][0]["score_delta"], 2.698)
            self.assertEqual(change["new_period_count"], 1)
            self.assertEqual(len(card["descriptive_change"]["points"]), 3)
            self.assertIsNone(card["anomaly_metric"]["z_score"])
            self.assertFalse(card["map_eligible"])
            self.assertFalse(card["warning_approved"])

            current, change, h = cycle(3, [oct_row, nov_row], healthy=False)
            self.assertEqual(current["count_total"], 0)
            self.assertEqual(change["new_period_count"], 0)
            self.assertIsNone(h["series"][0]["points"][-1]["score"])

            current, change, h = cycle(4, [oct_row, nov_row])
            self.assertEqual(current["series"][0]["id"], first_id)
            self.assertEqual(change["entries"][0]["status"], "prior_unavailable")
            self.assertIsNone(change["entries"][0]["score_delta"])
            self.assertEqual(change["new_period_count"], 0)
            self.assertEqual([p["new_period"] for p in h["series"][0]["points"]],
                             [True, False, True, False, False])

if __name__ == "__main__":
    unittest.main()
