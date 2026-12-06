import unittest
from scripts.summarize_ux_trials import summarize


def row(side="dashboard", **overrides):
    return {
        "participant": "anonymous-1", "revision": "fixture", "device": "desktop",
        "page": "example", "pair": "1", "interface": side, "seconds": "25",
        "correct_facets": "3" if side == "dashboard" else "2",
        "unsupported_claims": "0", "timed_out": "no", **overrides,
    }


class UsabilityTrialTests(unittest.TestCase):
    def test_complete_pair(self):
        result = summarize([row(), row("comparison")])
        self.assertEqual(result["complete_pair_count"], 1)
        self.assertEqual(result["candidate_pass_count"], 1)

    def test_missing_comparator_is_not_a_pass_or_fail(self):
        result = summarize([row()])
        self.assertEqual(result["complete_pair_count"], 0)
        self.assertIsNone(result["results"][0]["candidate_pass"])

    def test_equal_accuracy_not_improvement(self):
        result = summarize([row(), row("comparison", correct_facets="3")])
        self.assertFalse(result["results"][0]["candidate_pass"])

    def test_timeout_unsupported_or_incomplete_answer_fails(self):
        for changes in ({"seconds": "30.1"}, {"timed_out": "yes"},
                        {"unsupported_claims": "1"}, {"correct_facets": "2"}):
            result = summarize([row(**changes), row("comparison")])
            self.assertEqual(result["candidate_fail_count"], 1)

    def test_device_and_revision_not_combined(self):
        result = summarize([row(), row("comparison", device="phone"),
                            row("comparison", revision="other")])
        self.assertEqual(result["pair_count"], 3)
        self.assertEqual(result["complete_pair_count"], 0)

    def test_invalid_inputs(self):
        for changes in ({"seconds": "nan"}, {"seconds": "-1"},
                        {"correct_facets": "4"}, {"unsupported_claims": "-1"},
                        {"timed_out": "unknown"}, {"participant": ""}):
            with self.assertRaises(ValueError):
                summarize([row(**changes)])
        with self.assertRaises(ValueError):
            summarize([row(), row()])

    def test_empty_not_an_accepted_study(self):
        self.assertEqual(summarize([])["status"], "no_trials")


if __name__ == "__main__":
    unittest.main()
