"""Source-matched physical baselines: no fabricated readiness, denominator or warning."""
import datetime as dt
from pathlib import Path
import tempfile
import json
from copy import deepcopy
import unittest

from cairn_metric_baselines import (SCHEMA,measure_archive,build,full_metric_archive,
                                   retain_snapshot,snapshot_digest,HISTORY_SCHEMA)
from ops_pipeline import write_json

UTC=dt.timezone.utc
NOW=dt.datetime(2026,11,20,20,0,tzinfo=UTC)
GOOD={"ons_br":{"status":"current_partial"},"sg_mpa":{"status":"current_partial"}}

def ons(day, value,area="SECO"):
    stamp=day.replace(hour=23,minute=30,second=0,microsecond=0)
    return {"id":"test-ons-"+area+"-"+stamp.isoformat(),
        "collection_mode":"ons_br","event_at":stamp.isoformat(),
        "source_measurement":{"name":"verified_half_hour_global_load",
        "value":value,"historical_verified_not_live":True,
        "load_area_code":area}}

def mpa(year,value=1200,kind="Container"):
    return {"id":"test-mpa-"+str(year)+"-"+kind,
        "collection_mode":"sg_mpa",
        "source_measurement":{"name":"monthly_vessel_arrivals_over_75_gt",
        "period":f"{year}-10","vessel_type":kind,
        "not_live_tracking":True,"value":value}}

def package(rows):
    return {"schema":"aiba.family-archive.v1","records":rows,
        "public_snapshot_truncated":False}

class CohortBaselineTests(unittest.TestCase):
    def test_insufficient_histories_return_null_not_spurious_anomaly(self):
        x=measure_archive(package([ons(NOW-dt.timedelta(days=2),25000),
                                   mpa(2026,900)]),GOOD,NOW)
        self.assertEqual(x["schema"],SCHEMA)
        self.assertEqual(x["series_total"],2)
        for record in x["series"]:
            self.assertEqual(record["status"],"insufficient_or_incomplete_baseline")
            self.assertIsNone(record["historical_median"])
            self.assertIsNone(record["robust_deviation_score"])
            self.assertIsNone(record["calibrated_conflict_risk"])
            self.assertFalse(record["warning_approved"])

    def test_ons_weekday_halfhour_match_and_stale_health(self):
        latest=NOW-dt.timedelta(days=2)
        rows=[ons(latest,119)] + [ons(latest-dt.timedelta(days=7*i),100+i)
                                    for i in range(1,10)]
        # A different weekday and another area must never contaminate
        # this source-specific weekday + half-hour cohort.
        rows += [ons(latest-dt.timedelta(days=1),200000),
                 ons(latest-dt.timedelta(days=7),9,"NE")]
        record=next(x for x in measure_archive(package(rows),GOOD,NOW)["series"]
                    if x["series"]=="br-ons:SECO")
        self.assertEqual(record["status"],"descriptive_matched_cohort")
        self.assertEqual(record["independent_comparable_periods"],9)
        self.assertGreater(record["robust_deviation_score"],0)
        self.assertEqual(record["unit"],"MWmed")
        blocked=next(x for x in measure_archive(package(rows),
                    {"ons_br":{"status":"stale_or_unavailable"}},NOW)["series"]
                    if x["series"]=="br-ons:SECO")
        self.assertIsNone(blocked["robust_deviation_score"])

    def test_mpa_calendar_month_type_and_prior_distinct_years(self):
        rows=[mpa(2026,1500),mpa(2025,1000),mpa(2024,900),mpa(2023,1100),
              mpa(2025,99999,"Tanker"),
              {"collection_mode":"sg_mpa","source_measurement":{
                "name":"monthly_vessel_arrivals_over_75_gt",
                "period":"2026-09","vessel_type":"Container",
                "value":10,"not_live_tracking":True}}]
        result=measure_archive(package(rows),GOOD,NOW)
        main=next(x for x in result["series"] if x["series"]=="sg-mpa:Container")
        self.assertEqual(main["comparable_historical_points"],3)
        self.assertEqual(main["historical_median"],1000)
        self.assertEqual(main["status"],"descriptive_matched_cohort")
        self.assertIsNone(main["directional_hypothesis_evidence"])

    def test_zero_mad_is_not_division_by_zero_or_war_signal(self):
        latest=NOW-dt.timedelta(days=2)
        rows=[ons(latest,111)] + [ons(latest-dt.timedelta(days=7*i),100)
                                    for i in range(1,10)]
        report=measure_archive(package(rows),GOOD,NOW)
        x=report["series"][0]
        self.assertTrue(x["zero_mad_no_division"])
        self.assertIsNone(x["robust_deviation_score"])
        self.assertEqual(report["series_with_matched_cohort"],1)
        self.assertEqual(report["series_ready_for_descriptive_deviation"],0)

    def test_noncanonical_measurement_identities_excluded(self):
        fractional=ons(NOW-dt.timedelta(days=2),100)
        fractional["event_at"]="2026-11-18T23:30:00.000001+00:00"
        not_verified=ons(NOW-dt.timedelta(days=2),100)
        not_verified["source_measurement"]["historical_verified_not_live"]="true"
        noncanonical=mpa(2026)
        noncanonical["source_measurement"]["period"]="2026-9"
        empty=mpa(2026,kind=" ")
        report=measure_archive(package([fractional,not_verified,noncanonical,empty]),GOOD,NOW)
        self.assertEqual(report["series_total"],0)

    def test_defined_zero_deviation_is_ready(self):
        rows=[mpa(2026,100),mpa(2025,90),mpa(2024,100),mpa(2023,110)]
        report=measure_archive(package(rows),GOOD,NOW)
        self.assertEqual(report["series"][0]["robust_deviation_score"],0)
        self.assertEqual(report["series_with_matched_cohort"],1)
        self.assertEqual(report["series_ready_for_descriptive_deviation"],1)

    def test_duplicates_and_truncation_not_hidden(self):
        latest=NOW-dt.timedelta(days=2)
        src=ons(latest,3)
        conflict={**src,"source_measurement":{**src["source_measurement"],"value":4}}
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            measure_archive(package([src,conflict]),GOOD,NOW)
        x=measure_archive({"schema":"aiba.family-archive.v1",
                           "records":[src],"public_snapshot_truncated":True},GOOD,NOW)
        self.assertEqual(x["status"],"archive_public_cache_truncated_no_completeness")
        self.assertEqual(x["series"],[])

    def test_durable_shards_are_complete_even_when_public_cache_is_truncated(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)
            stamp=NOW-dt.timedelta(days=2)
            row=ons(stamp,120)
            shard={"schema":"aiba.family-archive.v1","roots":{
                "root_hash":{"information_root":"ons_root",
                             "members":{"stable_record":row}}}}
            write_json(state/"family_archive"/"manifest.json",
                {"schema":"aiba.family-archive.v1","bootstrapped":True})
            write_json(state/"family_archive"/"shards"/"00.json",shard)
            write_json(state/"latest"/"family_archive.json",{
                "schema":"aiba.family-archive.v1","public_snapshot_truncated":True,"records":[]})
            write_json(state/"latest"/"behavioral_registry.json",
                {"source_health":{"ons_br":{"status":"current_partial"}}})
            self.assertEqual(len(full_metric_archive(state)["records"]),1)
            result=build(state,clock=lambda:NOW)
            self.assertEqual(result["series_total"],1)
            self.assertEqual(result["eligible_anomaly_count"],0)
            self.assertTrue((state/"latest"/"metric_cohort_baselines.json").exists())

class SnapshotHistoryTests(unittest.TestCase):
    def test_idempotence_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            report = measure_archive(package([mpa(2026)]), GOOD, NOW)
            path = retain_snapshot(d, report)
            self.assertEqual(retain_snapshot(d, report), path)
            record = json.loads(path.read_text())
            self.assertEqual(record["schema"], HISTORY_SCHEMA)
            self.assertEqual(record["report"], report)
            self.assertEqual(record["report_sha256"], snapshot_digest(report))
            conflict = deepcopy(report)
            conflict["series"][0]["current_measured_value"] += 1
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                retain_snapshot(d, conflict)
            self.assertEqual(json.loads(path.read_text()), record)

    def test_as_computed_history_and_missingness_are_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d)
            first = build(state, clock=lambda: NOW)
            self.assertEqual(first["status"], "archive_unavailable_no_metric_scores")
            next_clock = NOW + dt.timedelta(hours=3)
            second = build(state, clock=lambda: next_clock)
            snapshots = sorted((state/"history"/"metric_cohort_baselines").rglob("*.json"))
            self.assertEqual(len(snapshots), 2)
            self.assertEqual(json.loads(snapshots[0].read_text())["report"], first)
            self.assertEqual(json.loads(snapshots[1].read_text())["report"], second)
            self.assertEqual(json.loads((state/"latest"/"metric_cohort_baselines.json").read_text()), second)

    def test_read_only_does_not_write_history(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d)
            build(state, clock=lambda: NOW, write=False)
            self.assertFalse((state/"history").exists())
            self.assertFalse((state/"latest").exists())

    def test_official_backfill_supersedes_revised_live_shard_value(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d)
            stamp = NOW - dt.timedelta(days=9)
            live_poll = ons(stamp, 10300.871, area="N")
            backfill_row = ons(stamp, 10306.81, area="N")
            backfill_row["id"] = "hist:ons_br:N:" + stamp.replace(hour=23, minute=30).isoformat()
            backfill_row["historical_backfill"] = True
            shard = {"schema": "aiba.family-archive.v1", "roots": {
                "ons_root": {"information_root": "ons_br:N",
                             "members": {live_poll["id"]: live_poll}}}}
            write_json(state/"family_archive"/"manifest.json",
                       {"schema": "aiba.family-archive.v1", "bootstrapped": True})
            write_json(state/"family_archive"/"shards"/"00.json", shard)
            write_json(state/"metric_history"/"official_metric_backfill.json", {
                "schema": "cairn.metric-historical-backfill.v1",
                "records": [backfill_row],
            })
            write_json(state/"latest"/"behavioral_registry.json",
                       {"source_health": {"ons_br": {"status": "current_partial"}}})
            merged = full_metric_archive(state)
            self.assertEqual(len(merged["records"]), 1)
            self.assertEqual(merged["records"][0]["source_measurement"]["value"], 10306.81)
            result = build(state, clock=lambda: NOW, write=False)
            self.assertEqual(result["series_total"], 1)
            self.assertEqual(result["series"][0]["current_measured_value"], 10306.81)


if __name__=="__main__":unittest.main()
