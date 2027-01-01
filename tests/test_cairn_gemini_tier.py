"""Unit tests for two-tier Google Gemini + local Phi incremental batching."""
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import unittest
from urllib import error

from dashboard.semantic_ach import digest, evidence_packet
from scripts.cairn_gemini_batch import ask_gemini, merge_fallback_results, run_batch
from scripts.cairn_phi_incremental import SCHEMA, assemble, prepare
from scripts.cairn_phi_local import MODEL as PHI_MODEL, PhiValidationError
from tests.test_semantic_ach import index

NOW = dt.datetime(2027, 1, 1, 22, 0, tzinfo=dt.timezone.utc)


def _valid_answer(pkt):
    return {
        "interpretations": [
            {
                "hypothesis_index": i,
                "meaning": "This explanation describes a specific regional tension shift.",
                "discriminator": "Check independent dated official shipping and airspace notices.",
            }
            for i in range(len(pkt["hypotheses"]))
        ],
        "evidence_notes": [
            {
                "evidence_key": pkt["evidence_families"][0]["evidence_key"],
                "observation": "Source title indicates temporary maritime alert activity.",
                "verification_step": "Verify official bulletin effective dates directly.",
                "basis": "title_only",
            }
        ],
    }


class CairnGeminiTierTests(unittest.TestCase):
    def test_ask_gemini_falls_back_on_404_model_and_validates_strictly(self):
        doc = index()
        pkt = evidence_packet(doc["hypotheses"][0])
        seen_models = []

        def transport(model, _key, _payload):
            seen_models.append(model)
            if model == "gemini-3.8-flash":
                raise error.HTTPError("https://example.test", 404, "Not Found", {}, io.BytesIO(b""))
            return {
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(_valid_answer(pkt))}]}}
                ]
            }

        res = ask_gemini(pkt, "fake-key", models=("gemini-3.8-flash", "gemini-3.5-flash-lite"), transport=transport)
        self.assertEqual(seen_models, ["gemini-3.8-flash", "gemini-3.5-flash-lite"])
        self.assertEqual(res["model_family"], "gemini-3.5-flash-lite")
        self.assertEqual(res["evaluations"], [])
        self.assertFalse(res["analyst_approved"])

    def test_ask_gemini_fails_closed_on_fabricated_key(self):
        doc = index()
        pkt = evidence_packet(doc["hypotheses"][0])
        bad = _valid_answer(pkt)
        bad["evidence_notes"][0]["evidence_key"] = "invented:key"

        def transport(_model, _key, _payload):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(bad)}]}}]}

        with self.assertRaises(PhiValidationError) as ctx:
            ask_gemini(pkt, "fake-key", models=("gemini-3.8-flash",), transport=transport)
        self.assertEqual(ctx.exception.code, "invalid_evidence_key")

    def test_two_tier_batch_handles_emergent_plus_standing_and_phi_fallback_merge(self):
        doc = index()
        doc["generated_at"] = "2027-01-01T21:00:00Z"
        emergent = {
            **doc["hypotheses"][0],
            "id": "emergent:cuba",
            "title": "Cuba: Military strikes & shipping risk",
            "origin": "dynamic_emergent",
        }
        doc["hypotheses"].append(emergent)

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            fb = Path(tmp) / "fallback"
            prep = prepare(doc, {}, work, now=NOW, max_cases=40)
            self.assertEqual(prep["changed"], 2)

            def runner(packet, _key):
                if packet["case_id"] == "taiwan":
                    raise PhiValidationError("invalid_json")
                out = _valid_answer(packet)
                return {
                    "interpretations": out["interpretations"],
                    "evaluations": [],
                    "evidence_notes": [],
                    "grounding_mode": "title_only",
                    "grounding_passages_inspected": 0,
                    "model_family": "gemini-3.8-flash",
                    "interpretation_only": True,
                    "source_truth_not_verified": True,
                    "analyst_approved": False,
                }

            batch_res = run_batch(work, fallback_dir=fb, api_key="fake-key", clock=NOW, runner=runner)
            self.assertEqual(batch_res["completed"], 1)
            self.assertEqual(batch_res["fallback"], 1)
            self.assertEqual(json.loads((fb / "hypotheses.json").read_text())["hypotheses"][0]["id"], "taiwan")

            # Simulate local Phi resolving the fallback case cleanly without overwriting Gemini's emergent row.
            taiwan_pkt = evidence_packet(doc["hypotheses"][0])
            fb_sem = {
                "schema": "cairn.semantic-ach.v1",
                "generated_at": NOW.isoformat().replace("+00:00", "Z"),
                "model": PHI_MODEL,
                "status": "provisional_only",
                "cases": {
                    "taiwan": {
                        "status": "provisional_complete",
                        "interpretations": _valid_answer(taiwan_pkt)["interpretations"],
                        "evaluations": [],
                        "evidence_notes": [],
                        "grounding_mode": "title_only",
                        "grounding_passages_inspected": 0,
                        "model_family": PHI_MODEL,
                        "interpretation_only": True,
                        "source_truth_not_verified": True,
                        "analyst_approved": False,
                        "source_references": taiwan_pkt["evidence_families"],
                        "input_sha256": digest(taiwan_pkt),
                    }
                },
            }
            (fb / "semantic_ach.json").write_text(json.dumps(fb_sem))
            merged = merge_fallback_results(work, fb)
            self.assertEqual(merged["merged"], 1)

            assembled = assemble(doc, {}, work, now=NOW, max_cases=40)
            self.assertEqual(assembled["summary"]["new_provisional"], 2)
            self.assertEqual(assembled["cases"]["emergent:cuba"]["model_family"], "gemini-3.8-flash")
            self.assertEqual(assembled["cases"]["taiwan"]["model_family"], PHI_MODEL)


if __name__ == "__main__":
    unittest.main()
