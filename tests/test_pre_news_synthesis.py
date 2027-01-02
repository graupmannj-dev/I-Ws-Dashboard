"""Unit tests for pre-news synthesis, GDELT claim checking, and emergent hypotheses."""
import unittest

from dashboard.pre_news_synthesis import SCHEMA, build


class PreNewsSynthesisTests(unittest.TestCase):
    def test_distinguishes_media_only_gdelt_surge_from_pre_media_convergence(self):
        collected = {
            "hotspots": [
                {
                    "id": "gdelt_BILAT_AUS_PAK",
                    "name": "AUS–Pakistan",
                    "scope": "Algorithmic lead",
                    "summary": "GDELT surge 45 vs 8.",
                    "metrics": {"recent": 45, "baseline": 8, "ratio": 5.2},
                    "sample_article_urls": ["https://example.org/news1"],
                }
            ]
        }
        registry = {
            "source_health": {
                "official": {"status": "current", "checked_at": "2026-12-09T10:00:00Z"},
                "ioda": {"status": "current", "checked_at": "2026-12-09T10:00:00Z"},
            },
            "records": [
                {
                    "id": "off-ve",
                    "collection_mode": "official",
                    "source_family": "protective_notice",
                    "provider": "US State Department",
                    "title": "Venezuela - Level 4: Do Not Travel",
                    "source_url": "https://travel.state.gov/ve",
                },
                {
                    "id": "ioda-ve",
                    "collection_mode": "ioda",
                    "source_family": "internet_reachability",
                    "provider": "IODA",
                    "title": "IODA detected connectivity anomaly: country VE",
                    "source_url": "https://ioda.inetintel.cc.gatech.edu/country/VE",
                    "geography": {"key": "country:VE", "label": "VE"},
                },
            ],
        }
        globe_events = [
            {
                "id": "convergence:venezuela",
                "title": "Venezuela: Multi-stream active warning & infrastructure/operational signal",
                "severity": "active",
                "tier_label": "Active",
                "category": "Multi-source convergence (unreviewed)",
                "provider": "State Dept + IODA",
                "lat": 6.42,
                "lon": -66.58,
                "url": "https://ioda.inetintel.cc.gatech.edu/country/VE",
                "detail": "Official + IODA convergence",
                "coordinate_precision": "Source-declared country centroid; NOT incident GPS",
            }
        ]
        result = build(
            collected=collected,
            gdelt_trends={"cases": {}},
            registry=registry,
            descriptive_series={},
            watchlist={},
            globe_events=globe_events,
            country_centers={"venezuela": (6.42, -66.58), "pakistan": (30.37, 69.34)},
            generated_at="2026-12-09T12:00:00Z",
        )
        self.assertEqual(result["schema"], SCHEMA)
        self.assertFalse(result["analyst_approved"])
        self.assertFalse(result["probability_claimed"])

        # GDELT AUS-Pakistan surge has zero supporting alt feeds -> flagged media_only_uncorroborated
        checks = {x["id"]: x for x in result["narrative_checks"]}
        self.assertEqual(checks["gdelt_BILAT_AUS_PAK"]["verdict"], "media_only_uncorroborated")
        self.assertLess(checks["gdelt_BILAT_AUS_PAK"]["provisional_balance"]["score"], 0)

        # Venezuela active convergence has no GDELT alert -> pre_news_divergence + emergent hypothesis
        self.assertTrue(any(d["country"] == "venezuela" for d in result["pre_news_divergences"]))
        em = {e["id"]: e for e in result["emergent_hypotheses"]}
        self.assertIn("emergent:venezuela", em)
        self.assertFalse(em["emergent:venezuela"]["analyst_approved"])
        self.assertGreater(em["emergent:venezuela"]["provisional_balance"]["score"], 0)
        self.assertIn("emergent:gdelt_BILAT_AUS_PAK", em)

    def test_standing_case_pre_media_alternative_lead_detected(self):
        gdelt_trends = {
            "cases": {
                "iran_gulf": {
                    "status": "measured",
                    "media_share_ratio": 0.62,
                    "recent_coded_records": 520,
                    "baseline_coded_records": 3164,
                }
            }
        }
        registry = {
            "source_health": {"official": {"status": "current", "checked_at": "2026-12-09T10:00:00Z"}},
            "records": [
                {
                    "id": "off-ir",
                    "collection_mode": "official",
                    "source_family": "protective_notice",
                    "provider": "US State Department",
                    "title": "Iran - Level 4: Do Not Travel",
                    "source_url": "https://travel.state.gov/ir",
                }
            ],
        }
        result = build(gdelt_trends=gdelt_trends, registry=registry, generated_at="2026-12-09T12:00:00Z")
        row = result["narrative_checks"][0]
        self.assertEqual(row["id"], "case:iran_gulf")
        self.assertEqual(row["verdict"], "pre_media_alternative_lead")

    def test_cuba_multi_signal_crisis_not_truncated_by_hazards_or_slot_caps(self):
        # Reproduce Dec 28 scenario: hazards + duplicate GPSJam + 4 earlier GDELT leads + Cuba signals
        collected = {
            "hotspots": [
                {"id": f"gdelt_DOM_{i}", "name": f"{c} (domestic activity)", "scope": "Algorithmic lead",
                 "summary": "Surge", "metrics": {"recent": 20, "baseline": 5, "ratio": 3.0}, "sample_article_urls": []}
                for i, c in enumerate(["BGD", "FIN", "TCD", "LBN", "IRQ"])
            ] + [
                {"id": "gdelt_BILAT_CUB_USA", "name": "CUB–United States", "scope": "Algorithmic lead",
                 "summary": "Cuba-US surge", "metrics": {"recent": 60, "baseline": 6, "ratio": 8.4},
                 "sample_article_urls": ["https://example.org/cuba"]}
            ]
        }
        registry = {
            "source_health": {
                "bmkg_quake": {"status": "current_partial"},
                "gpsjam": {"status": "current_partial"},
                "commercial": {"status": "current"},
                "wiki_edits": {"status": "current"},
            },
            "records": [
                {"id": "c1", "collection_mode": "commercial", "source_family": "commercial_media",
                 "title": "US Shipping Was Threatened Says Trump Justifying Attack on Cuba",
                 "source_url": "https://maritime-executive.com/article/us-shipping"},
                {"id": "w1", "collection_mode": "wiki_edits", "source_family": "public_attention",
                 "title": "Wikipedia recent edits",
                 "source_measurement": {"most_edited_article_counts": [
                     {"title": "2026 United States attack on Cuba", "edits": 42}
                 ]}},
            ],
        }
        # Simulate 11 globe events including an earthquake and 3 duplicate-country Russia GPSJam cells
        globe_events = [
            {"id": "bmkg1", "title": "Bmkg Earthquake M6.8", "severity": "active", "provider": "bmkg_quake",
             "category": "earthquake", "lat": -9.0, "lon": 121.0},
            {"id": "ru1", "title": "Russia (54.1, 36.8): GPS interference", "severity": "high", "provider": "gpsjam",
             "category": "gnss", "lat": 54.1, "lon": 36.8},
            {"id": "ru2", "title": "Russia (60.7, 31.3): GPS interference", "severity": "high", "provider": "gpsjam",
             "category": "gnss", "lat": 60.7, "lon": 31.3},
            {"id": "ru3", "title": "Russia (52.8, 48.9): GPS interference", "severity": "high", "provider": "gpsjam",
             "category": "gnss", "lat": 52.8, "lon": 48.9},
        ] + [
            {"id": f"conv:{c}", "title": f"{c.title()}: Multi", "severity": "active", "provider": "ooni",
             "category": "network", "lat": 10.0 + i, "lon": 20.0 + i}
            for i, c in enumerate(["china", "pakistan", "myanmar", "iran", "ukraine", "sudan", "turkey", "brazil"])
        ]
        social_clusters = {
            "clusters": [
                {"id": "os1", "country": "cuba", "domain": "kinetic_escalation", "headline": "Cuba (kinetic): US precision strike",
                 "lead_url": "https://example.org/os1", "platforms": ["telegram", "bluesky"],
                 "independent_claims_count": 4, "raw_mentions_collapsed": 12, "platform_count": 2},
                {"id": "os2", "country": "cuba", "domain": "maritime_naval", "headline": "Cuba (maritime): Strike on Havana port",
                 "lead_url": "https://example.org/os2", "platforms": ["telegram"],
                 "independent_claims_count": 3, "raw_mentions_collapsed": 6, "platform_count": 1},
            ]
        }
        result = build(
            collected=collected,
            gdelt_trends={"cases": {}},
            registry=registry,
            descriptive_series={},
            watchlist={},
            globe_events=globe_events,
            country_centers={"cuba": (21.5, -79.5), "russia": (61.5, 105.0)},
            social_clusters=social_clusters,
            generated_at="2026-12-28T18:00:00Z",
        )
        em_ids = [e["id"] for e in result["emergent_hypotheses"]]
        self.assertNotIn("emergent:bmkg earthquake m6.8", em_ids)
        self.assertEqual(sum(1 for e in em_ids if "russia" in e), 1)
        cuba_em = next((e for e in result["emergent_hypotheses"] if "CUB" in e["id"] or "cuba" in e["id"].lower()), None)
        self.assertIsNotNone(cuba_em, f"Expected Cuba emergent hypothesis, got {em_ids}")
        self.assertEqual(cuba_em["tier"], "high")
        self.assertIsNotNone(cuba_em["lat"])
        sup_blob = " ".join(s.get("title", "") for s in cuba_em["supporting_items"])
        self.assertIn("Attack on Cuba", sup_blob)
        self.assertIn("2026 United States attack on Cuba", sup_blob)

    def test_emergent_titles_and_signals_use_plain_english_without_jargon(self):
        collected = {
            "hotspots": [
                {
                    "id": "gdelt_BILAT_CUB_IRN",
                    "name": "CUB–Iran",
                    "scope": "Algorithmic lead",
                    "summary": "Surge",
                    "metrics": {"recent": 60, "baseline": 2, "ratio": 30.0},
                    "sample_article_urls": ["https://example.org/cuba"],
                },
                {
                    "id": "gdelt_DOMESTIC_TCD",
                    "name": "TCD (domestic activity)",
                    "scope": "Algorithmic lead",
                    "summary": "Surge",
                    "metrics": {"recent": 20, "baseline": 3, "ratio": 6.6},
                    "sample_article_urls": [],
                },
            ]
        }
        registry = {
            "source_health": {"official": {"status": "current"}, "gpsjam": {"status": "current"}},
            "records": [
                {"id": "o1", "collection_mode": "official", "title": "Cuba - Level 3: Reconsider Travel",
                 "source_url": "https://travel.state.gov/cu"},
                {"id": "o2", "collection_mode": "official", "title": "Chad - Level 4: Do Not Travel",
                 "source_url": "https://travel.state.gov/td"},
            ],
        }
        social_clusters = {
            "clusters": [
                {
                    "id": "sc:cub:1",
                    "country": "cuba",
                    "domain": "kinetic_escalation",
                    "headline": "Cuba (kinetic): Reports of armed airstrikes on port infrastructure",
                    "lead_url": "https://example.com/cuba-strikes",
                    "platforms": ["telegram", "bluesky"],
                    "independent_claims_count": 3,
                    "raw_mentions_collapsed": 6,
                    "platform_count": 2,
                }
            ]
        }
        res = build(
            collected=collected,
            gdelt_trends={"cases": {}},
            registry=registry,
            descriptive_series={},
            watchlist={},
            globe_events=[],
            country_centers={"cuba": (21.5, -79.5), "chad": (15.4, 18.7)},
            social_clusters=social_clusters,
            generated_at="2027-01-01T12:00:00Z",
        )
        em = {e["id"]: e for e in res["emergent_hypotheses"]}
        cuba = em["emergent:gdelt_BILAT_CUB_IRN"]
        chad = em["emergent:gdelt_DOMESTIC_TCD"]
        self.assertTrue(cuba["title"].startswith("Cuba:"))
        self.assertNotIn("Active crisis signals", cuba["title"])
        self.assertTrue("strike" in cuba["title"].lower() or "shipping" in cuba["title"].lower())
        self.assertNotIn("OSINT", cuba["trigger_source"])
        self.assertNotIn("GDELT", cuba["trigger_source"])
        self.assertNotIn("GDELT", cuba["hypothesis_primary"])
        self.assertNotIn("OSINT", cuba["hypothesis_primary"])
        self.assertNotIn("Consistent with alternative", cuba["falsification_criteria"])
        self.assertNotIn("GNSS", cuba["falsification_criteria"])
        self.assertTrue(chad["title"].startswith("Chad:"))
        self.assertNotIn("TCD", chad["title"])
        self.assertNotIn("News coverage spike", chad["title"])
        for sup in cuba["supporting_items"]:
            self.assertNotIn("OSINT", sup["origin"])
            self.assertNotIn("GDELT", sup["origin"])

    def test_bilateral_gdelt_does_not_collate_unrelated_country_sensors_or_wildlife_fluff(self):
        collected = {
            "hotspots": [
                {
                    "id": "gdelt_BILAT_CUB_IRN",
                    "name": "CUB–Iran",
                    "scope": "Algorithmic lead",
                    "summary": "Co-mention surge",
                    "metrics": {"recent": 60, "baseline": 2, "ratio": 30.0},
                    "sample_article_urls": ["https://example.org/cuba-news"],
                },
                {
                    "id": "gdelt_BILAT_CHN_CUB",
                    "name": "CHN–Cuba",
                    "scope": "Algorithmic lead",
                    "summary": "Co-mention surge",
                    "metrics": {"recent": 40, "baseline": 2, "ratio": 18.6},
                    "sample_article_urls": ["https://example.org/china-news"],
                },
            ]
        }
        registry = {
            "source_health": {
                "official": {"status": "current"},
                "gpsjam": {"status": "current"},
                "ooni": {"status": "current"},
                "wiki_chokepoint_revs": {"status": "current"},
            },
            "records": [
                {"id": "o-cu", "collection_mode": "official", "title": "Cuba - Level 3: Reconsider Travel",
                 "source_url": "https://travel.state.gov/cu"},
                {"id": "w-cu", "collection_mode": "wiki_chokepoint_revs",
                 "title": "Wiki global top views (2026 United States attack on Cuba): 53,284 daily views — Cuba",
                 "source_url": "https://en.wikipedia.org/wiki/Cuba",
                 "source_measurement": {"name": "wikipedia_daily_top_views", "value": 53284}},
                {"id": "g-ir", "collection_mode": "gpsjam",
                 "title": "Strait of Hormuz / Persian Gulf corridor: GPS interference — 5.3% of flights affected (30 areas)",
                 "source_url": "https://gpsjam.org/ir",
                 "geography": {"latitude": 26.5, "longitude": 56.2},
                 "source_measurement": {"value": 5.3, "bad_aircraft": 90}},
                {"id": "oo-ir", "collection_mode": "ooni",
                 "title": "OONI IR signal probe anomaly 85.1% (1094/1286)",
                 "source_url": "https://explorer.ooni.org/country/IR",
                 "geography": {"key": "country:IR", "label": "IR"},
                 "source_measurement": {"value": 0.851, "measurement_count": 1286}},
                {"id": "oo-cn", "collection_mode": "ooni",
                 "title": "OONI CN signal probe anomaly 99.5% (369/371)",
                 "source_url": "https://explorer.ooni.org/country/CN",
                 "geography": {"key": "country:CN", "label": "CN"},
                 "source_measurement": {"value": 0.995, "measurement_count": 371}},
                {"id": "o-mm", "collection_mode": "official",
                 "title": "Burma - Level 4: Do Not Travel",
                 "source_url": "https://travel.state.gov/mm"},
                {"id": "oo-mm", "collection_mode": "ooni",
                 "title": "OONI MM whatsapp probe anomaly 86.7% (117/135)",
                 "source_url": "https://explorer.ooni.org/country/MM",
                 "geography": {"key": "country:MM", "label": "MM"},
                 "source_measurement": {"value": 0.867, "measurement_count": 135}},
            ],
        }
        social_clusters = {
            "clusters": [
                {
                    "id": "sc:mm:fluff",
                    "country": "myanmar",
                    "domain": "general_geopolitical",
                    "headline": "Myanmar (general geopolitical): We found rhino horn, leopard skin and tiger claw",
                    "lead_url": "https://example.com/mm-wildlife",
                    "platforms": ["rss", "bluesky"],
                    "independent_claims_count": 2,
                    "raw_mentions_collapsed": 3,
                    "platform_count": 2,
                },
                {
                    "id": "sc:cn:space",
                    "country": "china",
                    "domain": "general_geopolitical",
                    "headline": "China (general geopolitical): Chinese astronauts ring in 2027 from orbit",
                    "lead_url": "https://example.com/cn-space",
                    "platforms": ["rss", "bluesky"],
                    "independent_claims_count": 3,
                    "raw_mentions_collapsed": 5,
                    "platform_count": 2,
                },
            ]
        }
        res = build(
            collected=collected,
            gdelt_trends={"cases": {}},
            registry=registry,
            descriptive_series={},
            watchlist={},
            globe_events=[],
            country_centers={"cuba": (21.5, -79.5), "iran": (32.4, 53.7), "china": (35.8, 104.1), "myanmar": (21.9, 95.9)},
            social_clusters=social_clusters,
            generated_at="2027-01-01T18:00:00Z",
        )
        em = {e["id"]: e for e in res["emergent_hypotheses"]}
        cuba = em["emergent:gdelt_BILAT_CUB_IRN"]
        cuba_blob = " ".join(s.get("title", "") for s in cuba["supporting_items"])
        self.assertNotIn("Hormuz", cuba_blob)
        self.assertNotIn("OONI IR", cuba_blob)
        self.assertNotIn("Iran", cuba["hypothesis_primary"])
        self.assertIn("Cuba", cuba_blob)

        china = em["emergent:gdelt_BILAT_CHN_CUB"]
        china_blob = " ".join(s.get("title", "") for s in china["supporting_items"])
        self.assertNotIn("attack on Cuba", china_blob)
        self.assertNotIn("astronauts", china_blob)
        self.assertNotIn("Cuba", china["hypothesis_primary"])
        self.assertNotIn("emergent:osint:myanmar", em)

    def test_bilateral_gdelt_links_related_corridor_and_direct_cross_mentions(self):
        from dashboard.pre_news_synthesis import build

        collected = {
            "hotspots": [
                {
                    "id": "gdelt_BILAT_SAU_YEM",
                    "name": "Saudi Arabia–Yemen",
                    "scope": "Algorithmic lead",
                    "summary": "Houthi strikes targeting Saudi infrastructure.",
                    "metrics": {"recent": 45, "baseline": 12, "ratio": 3.75},
                    "sample_article_urls": ["https://reuters.com/world/saudi-yemen-1"],
                },
            ]
        }
        registry = {
            "source_health": {
                "gpsjam": {"status": "current"},
                "ooni": {"status": "current"},
                "official": {"status": "current"},
            },
            "records": [
                {
                    "id": "sa-oil",
                    "collection_mode": "commercial",
                    "title": "Saudi civil defence confirms PIF Tower damage",
                    "source_url": "https://example.com/sa-pif",
                    "geography": {"key": "country:SA", "label": "SA"},
                },
                {
                    "id": "ye-gps",
                    "collection_mode": "gpsjam",
                    "title": "GPSJam Red Sea / Bab el-Mandeb: GPS interference — 9.2% of flights affected (85 areas)",
                    "source_url": "https://gpsjam.org/redsea",
                    "geography": {"key": "corridor:red_sea_babelmandeb", "latitude": 13.5, "longitude": 42.8},
                    "source_measurement": {"corridor_id": "red_sea_babelmandeb", "value": 9.2, "bad_aircraft": 85},
                },
                {
                    "id": "ye-houthi",
                    "collection_mode": "official",
                    "title": "Houthis issue warning concerning Saudi Red Sea ports",
                    "source_url": "https://example.com/ye-houthi-saudi",
                    "geography": {"key": "country:YE", "label": "YE"},
                },
                {
                    "id": "cn-ooni",
                    "collection_mode": "ooni",
                    "title": "OONI CN signal probe anomaly 99.0% (300/303)",
                    "source_url": "https://explorer.ooni.org/country/CN",
                    "geography": {"key": "country:CN", "label": "CN"},
                    "source_measurement": {"value": 0.99, "measurement_count": 303},
                },
            ],
        }
        res = build(
            collected=collected,
            gdelt_trends={"cases": {}},
            registry=registry,
            descriptive_series={},
            watchlist={},
            globe_events=[],
            country_centers={"saudi arabia": (24.04, 43.59), "yemen": (15.51, 46.47), "china": (35.8, 104.1)},
            social_clusters={
                "clusters": [
                    {
                        "id": "sc:ye:pipeline",
                        "country": "yemen",
                        "domain": "kinetic_escalation",
                        "headline": "Houthis claim attacks on Saudi East-West oil pipeline",
                        "lead_url": "https://example.com/houthi-pipeline",
                        "platforms": ["bluesky", "telegram"],
                        "independent_claims_count": 3,
                        "raw_mentions_collapsed": 5,
                        "platform_count": 2,
                    }
                ]
            },
            generated_at="2027-01-01T18:00:00Z",
        )
        em = {e["id"]: e for e in res["emergent_hypotheses"]}
        sau_yem = em["emergent:gdelt_BILAT_SAU_YEM"]
        blob = " ".join(s.get("title", "") for s in sau_yem["supporting_items"])
        self.assertIn("Saudi", sau_yem["hypothesis_primary"])
        self.assertIn("Yemen", sau_yem["hypothesis_primary"])
        self.assertIn("Red Sea", blob)
        self.assertIn("East-West oil pipeline", blob)
        self.assertEqual(set(sau_yem["countries"]), {"saudi arabia", "yemen"})
        self.assertNotIn("OONI CN", blob)

    def test_multi_signal_gdelt_and_osint_elevates_to_active_and_links_news(self):
        from dashboard.pre_news_synthesis import build
        social_clusters = {
            "clusters": [
                {"id": f"sc:cub:{i}", "country": "cuba", "countries": ["cuba", "united states of america"], "domain": "kinetic_escalation",
                 "headline": f"Strike developments near Cuba report {i}", "lead_url": f"https://example.com/cuba/{i}",
                 "platforms": ["rss", "bluesky"], "latest_at": "2026-12-28T17:00:00Z", "independent_claims_count": 2, "raw_mentions_collapsed": 4, "platform_count": 2}
                for i in range(4)
            ]
        }
        collected = {
            "hotspots": [
                {"id": "gdelt_BILAT_CUB_USA", "name": "CUB–United States", "scope": "Algorithmic lead",
                 "summary": "Cuba-US surge", "metrics": {"recent": 50, "baseline": 16, "ratio": 3.125},
                 "sample_article_urls": ["https://reuters.com/world/cuba-report-1"]}
            ]
        }
        res = build(collected=collected, gdelt_trends={"cases": {}}, registry={}, descriptive_series={}, watchlist={},
                    globe_events=[], country_centers={"cuba": (21.72, -79.73)}, social_clusters=social_clusters,
                    generated_at="2026-12-28T18:00:00Z")
        cub = next(e for e in res["emergent_hypotheses"] if "CUB" in e["id"])
        self.assertIn(cub["tier"], ("active", "critical"))
        urls = [s.get("source_url") for s in cub["supporting_items"] if s.get("source_url")]
        self.assertTrue(any("reuters.com/world/cuba-report-1" in u for u in urls))


if __name__ == "__main__":
    unittest.main()
