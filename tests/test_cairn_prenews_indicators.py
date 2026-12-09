import datetime as dt
import tempfile
import unittest
from pathlib import Path

from alternative_sensor_pipeline import collect, urls
from behavioral_registry import create as create_registry
from collect_wikipedia import score_attention
from dashboard.build_atlas import _build_globe_events
from dashboard.pre_news_synthesis import build as build_pre_news

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


class CairnPrenewsIndicatorsTests(unittest.TestCase):
    def test_ooni_gpsjam_fx_stress_collect_and_flow_into_synthesis(self):
        def fake(url):
            if "api.ooni.io" in url:
                return {
                    "result": [
                        {
                            "probe_cc": "KH",
                            "measurement_count": 195,
                            "anomaly_count": 110,
                            "confirmed_count": 10,
                            "failure_count": 0,
                            "ok_count": 75,
                        },
                        {
                            "probe_cc": "JP",
                            "measurement_count": 500,
                            "anomaly_count": 5,
                            "confirmed_count": 0,
                            "failure_count": 0,
                            "ok_count": 495,
                        },
                    ]
                }
            if "gpsjam.org/data/manifest.csv" in url:
                lines = ["date,suspect,num_bad_aircraft_hexes,source"]
                for i in range(25):
                    day = (dt.date(2026, 11, 14) + dt.timedelta(days=i)).isoformat()
                    val = 950 if i == 24 else 400
                    lines.append(f"{day},false,{val},merged")
                return "\n".join(lines) + "\n"
            if "gpsjam.org/data/merged/" in url:
                if "2026-12-08" in url:
                    return (
                        "hex,count_good_aircraft,count_bad_aircraft\n"
                        "842c933ffffffff,120,300\n"
                        "842c937ffffffff,80,100\n"
                    )
                raise ValueError("stale csv")
            if "api.frankfurter.app" in url:
                rates = {}
                base = dt.date(2026, 11, 10)
                for i in range(22):
                    d = (base + dt.timedelta(days=i)).isoformat()
                    rates[d] = {"TRY": 42.0, "BRL": 5.6}
                rates["2026-12-08"] = {"TRY": 42.1, "BRL": 5.6}
                rates["2026-12-09"] = {"TRY": 44.5, "BRL": 5.61}
                return {"amount": 1.0, "base": "USD", "rates": rates}
            raise AssertionError(f"Unexpected url: {url}")

        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            res = collect(state, clock=lambda: NOW, fetcher=fake, selected=("ooni", "gpsjam", "fx_stress"))
            self.assertEqual(res["ooni"]["status"], "partial")
            self.assertGreaterEqual(res["ooni"]["records"], 1)
            self.assertEqual(res["gpsjam"]["status"], "partial")
            self.assertGreaterEqual(res["gpsjam"]["records"], 2)
            self.assertEqual(res["fx_stress"]["status"], "partial")
            self.assertGreaterEqual(res["fx_stress"]["records"], 1)

            reg = create_registry(state, clock=lambda: NOW, run_id="test", write=True)
            modes = {r["collection_mode"] for r in reg["records"]}
            self.assertEqual(modes, {"ooni", "gpsjam", "fx_stress"})

            events = _build_globe_events(
                registry=reg,
                descriptive_series={},
                friction={},
                country_centers={"cambodia": (12.6, 104.9), "turkey": (39.0, 35.2), "iran": (32.4, 53.7)},
                render_time=NOW,
            )
            gps_events = [e for e in events if e.get("provider") == "gpsjam"]
            self.assertTrue(gps_events)
            self.assertEqual(gps_events[0]["severity"], "high")
            ooni_events = [e for e in events if e.get("provider") == "ooni"]
            self.assertTrue(ooni_events)
            fx_events = [e for e in events if e.get("provider") == "fx_stress"]
            self.assertTrue(fx_events)

            synth = build_pre_news(
                registry=reg,
                gdelt_trends={"cases": []},
                globe_events=events,
                country_centers={"cambodia": (12.6, 104.9), "turkey": (39.0, 35.2), "iran": (32.4, 53.7)},
                generated_at="2026-12-09T12:00:00Z",
            )
            titles = [e["title"] for e in synth["emergent_hypotheses"]]
            self.assertTrue(any("Iran" in t or "Hormuz" in t or "Turkey" in t or "Türkiye" in t or "Cambodia" in t for t in titles), f"got titles={titles}")

    def test_chokepoint_wikipedia_attention_separated_from_country_flags(self):
        start = dt.date(2026, 10, 1)
        records = {"Canada": {}, "Iran": {}, "Strait_of_Hormuz": {}}
        for i in range(45):
            d = (start + dt.timedelta(days=i)).isoformat()
            records["Canada"][d] = 1000 + (i % 4) * 20
            records["Iran"][d] = 500 + (i % 4) * 10
            records["Strait_of_Hormuz"][d] = 10000 if i == 44 else (180 + (i % 5) * 15)
        res = score_attention(records, dt.date(2026, 11, 14), threshold=3.0)
        self.assertEqual(res["recent_flags"], [])
        self.assertEqual(len(res["chokepoint_recent_flags"]), 1)
        self.assertEqual(res["chokepoint_recent_flags"][0]["name"], "Strait of Hormuz")


if __name__ == "__main__":
    unittest.main()
