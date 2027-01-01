#!/usr/bin/env python3
"""Two-tier AI batch interpreter: Google Gemini Free Tier primary, local Phi fallback.

Reads changed/expired hypothesis packets prepared by cairn_phi_incremental,
calls Google Gemini REST API with strict structured JSON and source-reference
verification (preserving evaluations=[] and analyst_approved=False), and routes
any unconfigured/failed/rate-limited cases (prioritizing live emergent alerts)
to a bounded local Phi fallback batch.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
from urllib import error, request

from dashboard.semantic_ach import SCHEMA as SEMANTIC_SCHEMA, digest, evidence_packet
from scripts.cairn_phi_local import (
    MAX_FAMILIES,
    MAX_NOTES,
    PhiValidationError,
    RESPONSE_SCHEMA,
    SYSTEM,
    _source_packet,
    _validate,
    _validate_grounding,
)

GEMINI_MODELS = (
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
)
PRIMARY_MODEL = GEMINI_MODELS[0]
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _gemini_schema(max_notes=MAX_NOTES):
    """Build Gemini-compatible uppercase OpenAPI schema without additionalProperties."""
    return {
        "type": "OBJECT",
        "properties": {
            "interpretations": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "hypothesis_index": {"type": "INTEGER"},
                        "meaning": {"type": "STRING"},
                        "discriminator": {"type": "STRING"},
                    },
                    "required": ["hypothesis_index", "meaning", "discriminator"],
                },
            },
            "evidence_notes": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "evidence_key": {"type": "STRING"},
                        "observation": {"type": "STRING"},
                        "verification_step": {"type": "STRING"},
                        "basis": {"type": "STRING", "enum": ["title_only", "inspected_passage"]},
                        "passage_id": {"type": "STRING"},
                    },
                    "required": ["evidence_key", "observation", "verification_step"],
                },
            },
        },
        "required": ["interpretations", "evidence_notes"],
    }


def _default_gemini_transport(model, api_key, payload, timeout=45):
    url = GEMINI_ENDPOINT.format(model=model)
    req = request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )
    with request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def ask_gemini(packet, api_key, *, models=GEMINI_MODELS, transport=None, grounder=None):
    """Query Google Gemini Free Tier with Phi-equivalent fail-closed schema validation."""
    if not api_key:
        raise PhiValidationError("gemini_not_configured")
    if grounder is not None:
        grounding = _validate_grounding(packet, grounder(packet))
    elif os.getenv("CAIRN_PHI_INSPECT_ORIGINALS") == "1":
        from scripts.cairn_phi_source_grounding import collect
        grounding = _validate_grounding(packet, collect(packet))
    else:
        grounding = None

    content = json.dumps(_source_packet(packet, grounding), ensure_ascii=False)
    send_fn = transport or _default_gemini_transport
    last_err = PhiValidationError("gemini_runtime_unavailable")

    for model in models:
        for attempt, max_notes in enumerate((MAX_NOTES, 3), start=1):
            payload = {
                "system_instruction": {"parts": [{"text": SYSTEM}]},
                "contents": [{"role": "user", "parts": [{"text": content}]}],
                "generationConfig": {
                    "temperature": 0.1,
                    "maxOutputTokens": 1200 if attempt == 1 else 1500,
                    "responseMimeType": "application/json",
                    "responseSchema": _gemini_schema(max_notes=max_notes),
                },
            }
            try:
                data = send_fn(model, api_key, payload)
                text = (
                    ((data.get("candidates") or [{}])[0].get("content") or {})
                    .get("parts", [{}])[0]
                    .get("text")
                )
                if not isinstance(text, str) or not text.strip():
                    raise PhiValidationError("empty_response")
                parsed = json.loads(text)
                validated = _validate(parsed, packet, grounding=grounding)
                validated["model_family"] = model
                validated["format_retry_succeeded"] = attempt > 1
                validated["attempts"] = attempt
                return validated
            except error.HTTPError as exc:
                if exc.code == 404:
                    last_err = PhiValidationError("gemini_model_not_found")
                    break  # Try next Gemini model
                if exc.code == 429:
                    raise PhiValidationError("gemini_rate_limited") from None
                last_err = PhiValidationError(f"gemini_http_{exc.code}")
                break
            except (json.JSONDecodeError, TypeError, KeyError):
                last_err = PhiValidationError("invalid_json")
                if attempt == 2:
                    break
            except PhiValidationError as exc:
                last_err = exc
                if exc.code not in ("invalid_note_count", "invalid_json", "incomplete_hypotheses") or attempt == 2:
                    break
            except (OSError, TimeoutError, error.URLError):
                last_err = PhiValidationError("gemini_transport_error")
                break
    raise last_err


def _prioritize_for_fallback(cases, cap=10):
    """If falling back to CPU Phi (bounded at 10), prioritize live emergent + standing equally cleanly."""
    emergent = [c for c in cases if str(c.get("id") or "").startswith("emergent:")]
    standing = [c for c in cases if not str(c.get("id") or "").startswith("emergent:")]
    half = min(len(emergent), max(cap // 2, cap - len(standing)))
    picked = emergent[:half] + standing[: max(0, cap - half)]
    if len(picked) < cap:
        seen = {c.get("id") for c in picked}
        for c in cases:
            if c.get("id") not in seen and len(picked) < cap:
                picked.append(c)
                seen.add(c.get("id"))
    return picked[:cap]


def run_batch(
    site_dir,
    *,
    fallback_dir=None,
    api_key=None,
    fallback_cap=10,
    clock=None,
    runner=None,
):
    """Run Tier 1 Gemini batch across all changed packets; route unfinished to fallback_dir."""
    site = Path(site_dir)
    hyp_path = site / "hypotheses.json"
    if not hyp_path.is_file():
        return {"completed": 0, "failed": 0, "fallback": 0, "model": None}
    payload = json.loads(hyp_path.read_text(encoding="utf-8"))
    cases = payload.get("hypotheses") or []
    at = (clock or dt.datetime.now(dt.timezone.utc)).isoformat().replace("+00:00", "Z")
    key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY") or "").strip()

    outputs = {}
    unfinished = []
    used_models = set()
    rate_limited = False

    for c in cases:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        cid = str(c["id"])
        if not key or rate_limited:
            unfinished.append(c)
            continue
        packet = evidence_packet(c)
        try:
            res = (runner or ask_gemini)(packet, key)
            used_models.add(res.get("model_family") or PRIMARY_MODEL)
            outputs[cid] = {
                "status": "provisional_complete",
                **res,
                "source_references": packet["evidence_families"],
                "input_sha256": digest(packet),
            }
        except PhiValidationError as exc:
            if exc.code == "gemini_rate_limited":
                rate_limited = True
            unfinished.append(c)
        except Exception:
            unfinished.append(c)

    primary_model = sorted(used_models)[0] if used_models else None
    sem = {
        "schema": SEMANTIC_SCHEMA,
        "generated_at": at,
        "model": primary_model,
        "status": "provisional_only" if outputs else "not_configured",
        "provisional_not_analyst_approved": True,
        "signed_evidence_modified": False,
        "cases": outputs,
    }
    (site / "semantic_ach.json").write_text(json.dumps(sem, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    fallback_cases = _prioritize_for_fallback(unfinished, cap=fallback_cap) if fallback_dir and unfinished else []
    if fallback_dir:
        fb = Path(fallback_dir)
        fb.mkdir(parents=True, exist_ok=True)
        fb_doc = {
            "schema": payload.get("schema") or "cairn.hypothesis-evidence.v1",
            "hypotheses": fallback_cases,
            "reviewed_hypotheses": payload.get("reviewed_hypotheses", 0),
        }
        (fb / "hypotheses.json").write_text(json.dumps(fb_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "completed": len(outputs),
        "failed": len(unfinished),
        "fallback": len(fallback_cases),
        "model": primary_model,
        "rate_limited": rate_limited,
    }


def merge_fallback_results(site_dir, fallback_dir):
    """Merge local Phi fallback outputs cleanly into work/semantic_ach.json without overwriting Gemini rows."""
    site = Path(site_dir)
    fb = Path(fallback_dir)
    primary_path = site / "semantic_ach.json"
    fb_path = fb / "semantic_ach.json"
    if not fb_path.is_file():
        return {"merged": 0}
    fb_doc = json.loads(fb_path.read_text(encoding="utf-8"))
    if primary_path.is_file():
        prim = json.loads(primary_path.read_text(encoding="utf-8"))
    else:
        prim = {
            "schema": SEMANTIC_SCHEMA,
            "generated_at": fb_doc.get("generated_at"),
            "model": fb_doc.get("model"),
            "status": fb_doc.get("status"),
            "provisional_not_analyst_approved": True,
            "signed_evidence_modified": False,
            "cases": {},
        }
    prim_cases = prim.setdefault("cases", {})
    merged = 0
    for cid, row in (fb_doc.get("cases") or {}).items():
        if not isinstance(row, dict):
            continue
        existing = prim_cases.get(cid)
        if isinstance(existing, dict) and existing.get("status") == "provisional_complete":
            continue
        if row.get("status") == "provisional_complete":
            prim_cases[cid] = row
            merged += 1
    if not prim.get("model") and fb_doc.get("model"):
        prim["model"] = fb_doc["model"]
    if prim_cases and prim.get("status") == "not_configured":
        prim["status"] = "provisional_only"
    primary_path.write_text(json.dumps(prim, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"merged": merged}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--fallback-site", required=False)
    ap.add_argument("--fallback-cap", type=int, default=10)
    ap.add_argument("--merge", action="store_true")
    args = ap.parse_args()
    if args.merge:
        if not args.fallback_site:
            ap.error("--merge requires --fallback-site")
        res = merge_fallback_results(args.site, args.fallback_site)
    else:
        res = run_batch(args.site, fallback_dir=args.fallback_site, fallback_cap=args.fallback_cap)
    print(json.dumps(res, sort_keys=True))


if __name__ == "__main__":
    main()
