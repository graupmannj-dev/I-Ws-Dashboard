"""Unit tests for awesome-osint derived integrations: Voidly, Phantom Tide, RSS hygiene, and page-diff."""

import datetime as dt
from pathlib import Path
import tempfile
import unittest

from alternative_sensor_pipeline import collect
from cairn_page_diff import check_pages
from cairn_social_osint import is_boilerplate_or_slop, load_watchlist, synthesize_social_clusters

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 10, 13, 0, tzinfo=UTC)


class TestOsintIntegrations(unittest.TestCase):
    def test_voidly_and_phantom_collect_with_attribution_and_lineage(self):
        def fake(url):
            if "api.voidly.ai" in url:
                return {
                    "dataAsOf": "2026-12-10T12:30:00Z",
                    "countries": [
                        {
                            "code": "IR",
                            "country": "Iran",
                            "score": 68,
                            "level": "high",
                            "trend": "worsening",
                            "samples": 80000,
                            "shrunkRate": 0.68,
                            "ingestionAsOf": "2026-12-10T12:30:00Z",
                            "blocked": ["WhatsApp", "Signal"],
                        },
                        {
                            "code": "CA",
                            "country": "Canada",
                            "score": 4,
                            "level": "low",
                            "samples": 40000,
                            "shrunkRate": 0.01,
                        },
                    ],
                }
            if "phantom.labs.jamessawyer.co.uk" in url:
                return {
                    "hours": 24,
                    "crossings": [
                        {
                            "event_id": "cross-1",
                            "when": "2026-12-10T12:15:00Z",
                            "who": {"icao24": "ae0001", "callsign": "RCH41"},
                            "what": {
                                "transition": "entered",
                                "airspace": {
                                    "feature_id": "sua-test",
                                    "name": "W-107",
                                    "restriction_label": "Special use airspace",
                                },
                            },
                            "where": {"lat": 39.2, "lon": -73.8},
                        }
                    ],
                }
            raise AssertionError(f"Unexpected URL: {url}")

        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            res = collect(state, clock=lambda: NOW, fetcher=fake, selected=("voidly_censorship", "phantom_airspace"))
            self.assertEqual(res["voidly_censorship"]["records"], 1)
            self.assertEqual(res["phantom_airspace"]["records"], 1)

            from ops_pipeline import load_json
            v_latest = load_json(state / "latest" / "voidly_censorship.json")
            rec = v_latest["records"][0]
            self.assertEqual(rec["information_root"], "ooni_derived:voidly:IR")
            self.assertEqual(rec["source_measurement"]["license"], "CC BY 4.0")

            p_latest = load_json(state / "latest" / "phantom_airspace.json")
            prec = p_latest["records"][0]
            self.assertEqual(prec["geography"]["latitude"], 39.2)
            self.assertIn("Phantom Tide", prec["source_measurement"]["attribution"])

    def test_page_diff_baseline_change_and_outage_isolation(self):
        pages = ({"id": "demo", "title": "Demo Notice", "url": "https://example.org/notice", "domain": "maritime_naval", "region": "global"},)
        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            # First run: captures baseline without claiming change
            r1 = check_pages(state, clock=lambda: NOW, fetcher=lambda u: "<html><body><p>Normal notice 12:01:02 UTC</p></body></html>", pages=pages)
            self.assertEqual(r1["changed_count"], 0)
            self.assertEqual(r1["pages"][0]["status"], "baseline_captured")

            # Second run with only volatile clock change: remains unchanged
            r2 = check_pages(state, clock=lambda: NOW, fetcher=lambda u: "<html><body><p>Normal notice 14:55:19 UTC</p></body></html>", pages=pages)
            self.assertEqual(r2["changed_count"], 0)
            self.assertEqual(r2["pages"][0]["status"], "unchanged")

            # Third run with real content edit: reports changed
            r3 = check_pages(state, clock=lambda: NOW, fetcher=lambda u: "<html><body><p>URGENT Strait notice issued</p></body></html>", pages=pages)
            self.assertEqual(r3["changed_count"], 1)
            self.assertEqual(r3["pages"][0]["status"], "changed")

            # Fourth run with outage: stays unavailable and retains prior hash
            def fail(u):
                raise TimeoutError("down")
            r4 = check_pages(state, clock=lambda: NOW, fetcher=fail, pages=pages)
            self.assertEqual(r4["available_count"], 0)
            self.assertEqual(r4["pages"][0]["status"], "unavailable")
            self.assertEqual(r4["pages"][0]["hash"], r3["pages"][0]["hash"])

    def test_social_watchlist_and_slop_filter(self):
        roster = load_watchlist()
        ids = {s["id"] for s in roster}
        self.assertIn("rss:citizenlab", ids)
        self.assertIn("rss:sans_isc", ids)

        self.assertTrue(is_boilerplate_or_slop("In summary, as an AI language model this Iran report is developing"))
        out = synthesize_social_clusters(
            [
                {
                    "source_id": "rss:citizenlab",
                    "source_name": "The Citizen Lab",
                    "platform": "rss",
                    "region": "global",
                    "domain_hint": "cyber_comms",
                    "published_at": "2026-12-10T12:00:00Z",
                    "post_url": "https://citizenlab.ca/test1",
                    "external_root": "https://citizenlab.ca/test1",
                    "text": "Iran telecommunications shutdown and deep packet inspection observed across mobile carriers.",
                },
                {
                    "source_id": "bsky:spam",
                    "source_name": "Spam",
                    "platform": "bluesky",
                    "region": "global",
                    "domain_hint": "conflict",
                    "published_at": "2026-12-10T12:05:00Z",
                    "post_url": "https://bsky.app/spam",
                    "external_root": None,
                    "text": "In summary, as an AI overview of Iran events, subscribe now for exclusive alerts.",
                },
            ],
            generated_at="2026-12-10T13:00:00Z",
        )
        self.assertEqual(out["summary"]["boilerplate_filtered"], 1)
        self.assertEqual(out["summary"]["clusters_count"], 1)


if __name__ == "__main__":
    unittest.main()
