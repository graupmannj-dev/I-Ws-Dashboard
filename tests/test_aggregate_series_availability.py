import hashlib
import unittest
from dashboard.aggregate_series_availability import build, REPORT, HISTORY

ROW = {"mode": "ons_br", "series": "br-ons:N", "unit": "MWmed"}
ID = "series:" + hashlib.sha256("\x1f".join(ROW.values()).encode()).hexdigest()[:20]

def artifact(schema, rows):
    return {"schema": schema, "warnings_approved": 0, "series": rows}

class SeriesAvailabilityTests(unittest.TestCase):
    def test_missing_is_not_zero_and_identity_stable(self):
        r = build({"series": []}, artifact(REPORT, [ROW]), artifact(HISTORY, [ROW]))
        self.assertEqual(r["unavailable_count"], 1)
        card = r["series"][0]
        self.assertEqual(card["id"], ID)
        self.assertEqual(card["state"], "unavailable")
        self.assertIsNone(card["descriptive_metric"]["robust_deviation_score"])
        self.assertFalse(card["map_eligible"])
        self.assertFalse(card["warning_approved"])
        self.assertFalse(card["new_activity"])

    def test_current_series_not_duplicated(self):
        self.assertEqual(build({"series": [{"id": ID}]},
                               artifact(REPORT, [ROW]), {})["series"], [])

    def test_known_from_history_only(self):
        self.assertEqual(build({"series": []}, {}, artifact(HISTORY, [ROW]))["series"][0]["id"], ID)

    def test_reject_unrecognized_series_and_schema(self):
        self.assertEqual(build({"series": []}, artifact(REPORT, [dict(ROW, unit="other")]),
                               artifact("other", [ROW]))["series"], [])
