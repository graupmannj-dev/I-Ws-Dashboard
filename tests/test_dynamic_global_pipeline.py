"""Tests for global dynamic discovery, family->hypothesis promotion, and lead-time tracking."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path

from alternative_sensor_pipeline import entry
from cairn_grid_and_bgp import dynamic_asn_discovery_url, extract_country_asns, ris
from cairn_lead_tracker import _supabase_creds, evaluate_lead_times
from cairn_prenews_indicators import adapt_gpsjam, adapt_wiki_top_pageviews
from cairn_social_osint import _tag_item
from dashboard.hypothesis_evidence import promote_emergent_hypotheses
from dashboard.pre_news_synthesis import build as build_pre_news
from dashboard.world_gazetteer import match_countries_in_text

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


class DynamicGlobalPipelineTests(unittest.TestCase):
    def test_world_gazetteer_discovers_countries_beyond_fixed_theaters(self):
        hits = match_countries_in_text("Power blackout across Quito raises port congestion alarms in Ecuador.")
        self.assertIn("ecuador", hits)
        countries, domain = _tag_item({
            "text": "Border shelling and evacuation reported near Pemba in Mozambique today.",
            "domain_hint": "conflict",
        })
        self.assertIn("mozambique", countries)
        self.assertEqual(domain, "kinetic_escalation")

    def test_gpsjam_surfaces_global_unmapped_h3_cluster(self):
        # 844b101ffffffff lies in Taiwan; 846b801ffffffff is well outside the 12 fixed corridors (Congo basin/central Africa)
        # First verify Hormuz hexes stay on corridor AND non-corridor high hexes trigger dyn_res1
        # Use two high-jam res-4 hexes sharing res-1 parent 816bfffffffffff (far from fixed corridors)
        csv_text = (
            "hex,count_good_aircraft,count_bad_aircraft\n"
            "846b801ffffffff,10,40\n"
            "846b803ffffffff,12,48\n"
        )
        rows = adapt_gpsjam(
            csv_text,
            NOW,
            "https://gpsjam.org/data/merged/2026-12-15-h3_4.csv",
            entry,
        )
        dyn = [r for r in rows if r.get("kind") == "gnss_dynamic_global_cluster"]
        self.assertEqual(len(dyn), 1)
        self.assertGreater(dyn[0]["source_measurement"]["value"], 70.0)
        self.assertIsNotNone(dyn[0]["geography"]["latitude"])

    def test_dynamic_wiki_top_views_and_dynamic_ripe_asns(self):
        wiki_payload = {
            "items": [{
                "articles": [
                    {"article": "Main_Page", "views": 5000000, "rank": 1},
                    {"article": "2026_Mozambique_protests", "views": 85000, "rank": 14},
                ]
            }]
        }
        w_rows = adapt_wiki_top_pageviews(
            wiki_payload,
            NOW,
            "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/2026/12/15",
            entry,
        )
        self.assertEqual(len(w_rows), 1)
        self.assertEqual(w_rows[0]["source_measurement"]["country"], "mozambique")

        d_url = dynamic_asn_discovery_url("EC")
        self.assertIn("resource=EC", d_url)
        asns = extract_country_asns({"status": "ok", "data": {"resources": {"asn": ["28006", "AS27947"]}}}, "EC")
        self.assertEqual(asns, {"AS28006": "EC", "AS27947": "EC"})
        r_rows = ris(
            {
                "status": "ok",
                "data": {
                    "resource": "AS28006",
                    "resource_type": "asn",
                    "query_endtime": "2026-12-16T11:30:00Z",
                    "updates": [{"starttime": "2026-12-16T11:00:00Z", "announcements": 42}],
                },
            },
            NOW,
            "https://stat.ripe.net/data/bgp-update-activity/data.json?resource=AS28006&num_hours=6",
            entry,
            allowed_asns=asns,
        )
        self.assertEqual(r_rows[0]["source_measurement"]["registered_network_country_hint"], "EC")

    def test_indicator_family_auto_promotes_to_hypothesis(self):
        dyn_bins = {
            "families": [{
                "id": "family:ecuador123",
                "title": "Ecuador · port / outage / blockade",
                "country": "ecuador",
                "state": "emerging",
                "new_activity": True,
                "information_root_count": 3,
                "source_families": ["internet_reachability", "maritime_restriction"],
                "providers": ["ooni", "maritime_feed"],
                "anomaly_metric": {"status": "calibrated_metric", "z_score": 3.4},
                "sources": [
                    {"title": "Ecuador OONI connectivity drop", "source_url": "https://ooni.org/", "collection_mode": "ooni"},
                    {"title": "Guayaquil port access notice", "source_url": "https://example.org/port", "collection_mode": "maritime"},
                ],
                "reason": "Cross-domain maritime & telecom disruption.",
            }]
        }
        syn = build_pre_news(
            collected={"hotspots": []},
            country_centers={"ecuador": (-1.8, -78.1)},
            dynamic_families=dyn_bins,
            generated_at="2026-12-16T12:00:00Z",
        )
        self.assertTrue(any(e["id"] == "emergent:family:family:ecuador123" for e in syn["emergent_hypotheses"]))
        hv = {"hypotheses": []}
        promote_emergent_hypotheses(hv, syn, generated_at="2026-12-16T12:00:00Z")
        self.assertEqual(len(hv["hypotheses"]), 1)
        self.assertEqual(hv["hypotheses"][0]["origin"], "dynamic_emergent")

    def test_lead_tracker_records_t0_and_confirms_t1_lead_hours(self):
        t0_payload = {
            "generated_at": "2026-12-15T06:00:00Z",
            "pre_news_synthesis": {
                "pre_news_divergences": [{
                    "title": "GPSJam Ecuador outage anomaly",
                    "country": "ecuador",
                    "provider": "gpsjam",
                    "observed_at": "2026-12-15T06:00:00Z",
                    "source_url": "https://gpsjam.org/",
                    "reason": "Active jamming while GDELT quiet.",
                }],
                "narrative_checks": [],
            },
        }
        open_rows = evaluate_lead_times(t0_payload, existing_rows=[], now=dt.datetime(2026, 12, 15, 6, 30, tzinfo=UTC))
        self.assertEqual(len(open_rows), 1)
        self.assertEqual(open_rows[0]["status"], "pre_news_open")

        t1_payload = {
            "generated_at": "2026-12-16T12:00:00Z",
            "pre_news_synthesis": {
                "pre_news_divergences": [],
                "narrative_checks": [{
                    "countries": ["ecuador"],
                    "media_share_ratio": 2.9,
                    "verdict": "corroborated_by_alternative",
                    "sample_urls": ["https://example.org/news-catchup"],
                }],
            },
        }
        confirmed = evaluate_lead_times(t1_payload, existing_rows=open_rows, now=NOW)
        self.assertEqual(len(confirmed), 1)
        self.assertEqual(confirmed[0]["status"], "strong_lead")
        self.assertEqual(confirmed[0]["lead_hours"], 30.0)
        import os
        old_env = {k: os.environ.get(k) for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SECRET_KEY")}
        try:
            os.environ["SUPABASE_URL"] = "https://example.supabase.co/"
            os.environ.pop("SUPABASE_SERVICE_ROLE_KEY", None)
            os.environ["SUPABASE_SECRET_KEY"] = "secret_fallback_test"
            self.assertEqual(_supabase_creds(), ("https://example.supabase.co", "secret_fallback_test"))
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_coastal_h3_cells_mapped_and_gpsjam_per_country_diversity(self):
        import json
        h3 = json.loads((Path(__file__).resolve().parent.parent / "data" / "h3_res1_centers.json").read_text(encoding="utf-8"))
        self.assertEqual(h3["cells"]["8145bffffffffff"]["country"], "cuba")
        self.assertEqual(h3["cells"]["814bbffffffffff"]["country"], "taiwan")
        self.assertEqual(h3["cells"]["8152fffffffffff"]["country"], "yemen")
        # 8445901ffffffff / 8445903ffffffff fall inside H3 res-1 parent 8145bffffffffff (Cuba)
        # Verify 10% jamming (>= 8% threshold) triggers a Cuba GNSS alert
        csv_text = (
            "hex,count_good_aircraft,count_bad_aircraft\n"
            "8445901ffffffff,90,10\n"
            "8445903ffffffff,90,10\n"
        )
        rows = adapt_gpsjam(csv_text, NOW, "https://gpsjam.org/data/merged/2026-12-15-h3_4.csv", entry)
        dyn = [r for r in rows if r.get("kind") == "gnss_dynamic_global_cluster"]
        self.assertEqual(len(dyn), 1)
        self.assertEqual(dyn[0]["source_measurement"]["country"], "cuba")


if __name__ == "__main__":
    unittest.main()
