import datetime as dt
import tempfile
import unittest
from pathlib import Path

from alternative_sensor_pipeline import collect as collect_sensors
from cairn_prenews_indicators import adapt_gdacs, adapt_wiki_chokepoint_revs
from cairn_social_osint import (
    parse_bluesky_feed,
    parse_rss_xml,
    parse_telegram_html,
    synthesize_social_clusters,
)
from dashboard.pre_news_synthesis import build as build_pre_news

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 9, 18, 0, tzinfo=UTC)
STAMP = "2026-12-09T17:30:00Z"


class CairnSocialOsintTests(unittest.TestCase):
    def test_parses_platforms_and_collapses_duplicate_reposted_claims(self):
        cutoff = NOW - dt.timedelta(hours=48)
        bsky_src = {"id": "bsky:test", "handle": "test.bsky.social", "region": "global", "domain": "maritime", "name": "TestBsky"}
        tg_src = {"id": "tg:test", "handle": "testtg", "region": "mena", "domain": "maritime", "name": "TestTG"}
        rss_src = {"id": "rss:test", "url": "https://example.org/feed.xml", "region": "maritime", "domain": "maritime", "name": "TestRSS"}

        bsky_posts = parse_bluesky_feed({
            "feed": [
                {
                    "post": {
                        "uri": "at://did:plc:abc/app.bsky.feed.post/xyz1",
                        "record": {
                            "createdAt": STAMP,
                            "text": "Tanker reports suspicious small-boat approach in the Strait of Hormuz near Bandar Abbas corridor.",
                        },
                        "embed": {"external": {"uri": "https://example.org/advisory/hormuz-01"}},
                    }
                },
                {
                    "reason": {"$type": "app.bsky.feed.defs#reasonRepost"},
                    "post": {
                        "uri": "at://did:plc:abc/app.bsky.feed.post/rep1",
                        "record": {"createdAt": STAMP, "text": "Pure repost should be ignored cleanly to avoid noise."},
                    },
                },
            ]
        }, bsky_src, cutoff, NOW)
        self.assertEqual(len(bsky_posts), 1)

        tg_html = (
            '<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="testtg/42">'
            '<div class="tgme_widget_message_text">Tanker reported small-boat approach in Strait of Hormuz corridor '
            '<a href="https://example.org/advisory/hormuz-01">source</a></div>'
            '<time datetime="2026-12-09T17:35:00+00:00"></time></div></div>'
            '<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="testtg/43">'
            '<div class="tgme_widget_message_text">GNSS interference disrupting shipping transponders near Hormuz today.</div>'
            '<time datetime="2026-12-09T17:45:00+00:00"></time></div></div>'
        )
        tg_posts = parse_telegram_html(tg_html, tg_src, cutoff, NOW)
        self.assertEqual(len(tg_posts), 2)

        rss_xml = (
            '<?xml version="1.0"?><rss version="2.0"><channel><title>Feed</title><item>'
            '<title>Oman Gulf maritime alert near Strait of Hormuz</title>'
            '<link>https://example.org/advisory/hormuz-02</link>'
            '<pubDate>Wed, 09 Dec 2026 17:40:00 GMT</pubDate>'
            '<description>Naval vessels cautioned transiting Strait of Hormuz.</description>'
            '</item></channel></rss>'
        )
        rss_posts = parse_rss_xml(rss_xml, rss_src, cutoff, NOW)
        self.assertEqual(len(rss_posts), 1)

        out = synthesize_social_clusters(bsky_posts + tg_posts + rss_posts, generated_at="2026-12-09T18:00:00Z")
        maritime = [c for c in out["clusters"] if c["country"] == "iran"]
        self.assertTrue(maritime)
        top = maritime[0]
        self.assertEqual(sorted(top["platforms"]), ["bluesky", "rss", "telegram"])
        # Shared https://example.org/advisory/hormuz-01 between bsky and tg collapsed from 4 raw posts to 3 distinct claims
        self.assertLess(top["independent_claims_count"], top["raw_mentions_collapsed"])
        self.assertEqual(top["signal_quality"], "multi_platform_corroborated")

        # Verify pre_news_synthesis cross-examines OSINT against physical GPSJam telemetry
        synth = build_pre_news(
            registry={
                "source_health": {"gpsjam": {"status": "current_partial"}},
                "records": [{
                    "id": "beh:gpsjam1",
                    "collection_mode": "gpsjam",
                    "title": "GPSJam Strait of Hormuz: 10.5% bad aircraft (90 hexes)",
                    "source_url": "https://gpsjam.org/",
                    "geography": {"key": "corridor:hormuz_persian_gulf", "latitude": 26.6, "longitude": 56.3},
                    "source_measurement": {"corridor_id": "hormuz_persian_gulf", "value": 10.5, "bad_aircraft": 3200},
                }],
            },
            collected={"hotspots": []},
            social_clusters=out,
            country_centers={"iran": (32.4, 53.7)},
            generated_at="2026-12-09T18:00:00Z",
        )
        self.assertGreaterEqual(synth["summary"]["osint_corroborated_count"], 1)
        iran_osint = [x for x in synth["osint_early_leads"] if x["country"] == "iran"]
        self.assertTrue(iran_osint)
        self.assertEqual(iran_osint[0]["cross_verdict"], "corroborated_ahead_of_news")
        self.assertTrue(any("emergent:osint:iran" == e["id"] for e in synth["emergent_hypotheses"]))

    def test_gdacs_and_wiki_chokepoint_revs_collect_cleanly(self):
        def fake(url):
            if "www.gdacs.org" in url:
                from cairn_national_sensors import xml_parse
                xml = (
                    '<?xml version="1.0"?><rss version="2.0" xmlns:gdacs="http://www.gdacs.org"><channel>'
                    '<title>GDACS</title><item><guid>TC100</guid>'
                    '<title>Red alert Tropical Cyclone in Bay of Bengal</title>'
                    '<link>http://www.gdacs.org/report.aspx?eventtype=TC&amp;eventid=100</link>'
                    '<pubDate>Wed, 09 Dec 2026 15:00:00 GMT</pubDate>'
                    '<gdacs:alertlevel>Red</gdacs:alertlevel>'
                    '<gdacs:eventtype>TC</gdacs:eventtype>'
                    '<gdacs:country>Bangladesh</gdacs:country>'
                    '<point>21.5 90.2</point>'
                    '</item></channel></rss>'
                )
                return xml_parse(xml.encode())
            if "en.wikipedia.org" in url:
                return {
                    "query": {
                        "pages": {
                            "1": {
                                "pageid": 1,
                                "title": "Strait of Hormuz",
                                "revisions": [
                                    {"timestamp": "2026-12-09T17:00:00Z", "revid": 1},
                                    {"timestamp": "2026-12-09T16:00:00Z", "revid": 2},
                                    {"timestamp": "2026-12-09T14:00:00Z", "revid": 3},
                                ],
                            }
                        }
                    }
                }
            raise AssertionError(url)

        with tempfile.TemporaryDirectory() as td:
            res = collect_sensors(Path(td), clock=lambda: NOW, fetcher=fake, selected=("gdacs", "wiki_chokepoint_revs"))
            self.assertEqual(res["gdacs"]["status"], "partial")
            self.assertEqual(res["gdacs"]["records"], 1)
            self.assertEqual(res["wiki_chokepoint_revs"]["status"], "partial")
            self.assertEqual(res["wiki_chokepoint_revs"]["records"], 13)

    def test_wire_dateline_stripped_before_country_tagging(self):
        from cairn_social_osint import _tag_item
        countries, domain = _tag_item({
            "text": "US Warship Spotted Off Cuba As Fears Of Military Strike Mount. By Alejandro Gael Montiel BUENOS AIRES, Dec 25 (Reuters) – The US navy deployed vessels near Cuba.",
            "domain_hint": "geopolitics",
        })
        self.assertIn("cuba", countries)
        self.assertIn("united states of america", countries)
        self.assertEqual(countries[0], "cuba")
        self.assertNotIn("argentina", countries)
        self.assertEqual(domain, "kinetic_escalation")

        c2, _ = _tag_item({
            "text": "The Russian Mission to the United Nations: The Security Council will hold an emergency meeting on the situation in Cuba and U.S. strike on Cuba.",
            "domain_hint": "geopolitics",
        })
        self.assertEqual(c2[0], "cuba")


if __name__ == "__main__":
    unittest.main()
