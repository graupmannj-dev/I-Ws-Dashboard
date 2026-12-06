#!/usr/bin/env python3
"""Summarize manually scored, paired usability trials; no web or data access.

A pair compares two interfaces on equivalent tasks. Results describe the
recorded participant and revision only, not a population or predictive skill.
"""
import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

FIELDS = ("participant", "revision", "device", "page", "pair", "interface",
          "seconds", "correct_facets", "unsupported_claims", "timed_out")
MAX_ROWS = 10000
BUDGET = 30.0


def summarize(rows):
    pairs = defaultdict(dict)
    for i, row in enumerate(rows, 1):
        if i > MAX_ROWS:
            raise ValueError("Too many trials")
        if not all(field in row for field in FIELDS):
            raise ValueError(f"Row {i}: missing fields")
        key = tuple(row[f].strip() for f in FIELDS[:5])
        if not all(key):
            raise ValueError(f"Row {i}: empty trial identifier")
        side = row["interface"].strip()
        if side not in {"dashboard", "comparison"} or side in pairs[key]:
            raise ValueError(f"Row {i}: invalid or duplicate interface")
        try:
            seconds = float(row["seconds"])
            facets = int(row["correct_facets"])
            unsupported = int(row["unsupported_claims"])
        except (ValueError, TypeError):
            raise ValueError(f"Row {i}: invalid score or time") from None
        timeout = row["timed_out"].strip().lower()
        if (not math.isfinite(seconds) or seconds < 0 or not 0 <= facets <= 3
                or unsupported < 0 or timeout not in {"yes", "no"}):
            raise ValueError(f"Row {i}: invalid trial values")
        pairs[key][side] = {
            "seconds": seconds, "correct_facets": facets,
            "unsupported_claims": unsupported, "timed_out": timeout == "yes",
            "within_budget": seconds <= BUDGET and timeout == "no",
        }

    results = []
    for key, trial in sorted(pairs.items()):
        result = dict(zip(FIELDS[:5], key))
        result["trials"] = trial
        result["complete_pair"] = len(trial) == 2
        result["candidate_pass"] = None
        if result["complete_pair"]:
            a, b = trial["dashboard"], trial["comparison"]
            # Equal assigned exposure, not necessarily identical measured
            # response times. A comparator timeout is reported separately.
            if a["within_budget"] and b["within_budget"]:
                result["candidate_pass"] = (
                    a["correct_facets"] == 3 and a["unsupported_claims"] == 0
                    and a["correct_facets"] > b["correct_facets"]
                )
            else:
                result["candidate_pass"] = False
        results.append(result)
    return {
        "status": "recorded_trials" if results else "no_trials",
        "budget_seconds": BUDGET,
        "pair_count": len(results),
        "complete_pair_count": sum(r["complete_pair"] for r in results),
        "candidate_pass_count": sum(r["candidate_pass"] is True for r in results),
        "candidate_fail_count": sum(r["candidate_pass"] is False for r in results),
        "results": results,
        "limitations": "Manual scoring; candidate criteria only. No population inference or operational evaluation.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        if args.csv.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("Trial file exceeds size limit")
        with args.csv.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames is None or any(k not in reader.fieldnames for k in FIELDS):
                raise ValueError("Trial header missing required fields")
            result = summarize(reader)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, AttributeError) as e:
        print(json.dumps({"status": "invalid_trials", "error": str(e)}))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
