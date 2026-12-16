#!/usr/bin/env python3
"""Evaluate CAIRN Sunday Weekly Roll-Up digests and custom hypothesis threshold email alerts."""
from __future__ import annotations

import argparse
from email.message import EmailMessage
import hashlib
import json
import os
from pathlib import Path
import smtplib
import sys
import urllib.request
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.weekly_rollup import render_email_html, render_email_text


def _load_supabase_subscribers() -> list[dict[str, Any]]:
    sb_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    sb_secret = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not (sb_url.startswith("https://") and sb_secret):
        return []
    headers = {
        "apikey": sb_secret,
        "Accept": "application/json",
        "User-Agent": "CAIRN-Notifications/1.0 (+https://github.com/graupmannj-dev/I-Ws-Dashboard)",
    }
    if not sb_secret.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {sb_secret}"
    try:
        prof_req = urllib.request.Request(f"{sb_url}/rest/v1/user_profiles?select=*", headers=headers)
        with urllib.request.urlopen(prof_req, timeout=20) as r:
            profiles = json.loads(r.read().decode("utf-8"))
        aor_req = urllib.request.Request(f"{sb_url}/rest/v1/user_aors?select=*", headers=headers)
        with urllib.request.urlopen(aor_req, timeout=20) as r:
            aors = json.loads(r.read().decode("utf-8"))
    except Exception:
        return []
    aors_by_user: dict[str, list[dict[str, Any]]] = {}
    for row in (aors if isinstance(aors, list) else []):
        if isinstance(row, dict) and row.get("user_id"):
            aors_by_user.setdefault(str(row["user_id"]), []).append(row)
    out: list[dict[str, Any]] = []
    for prof in (profiles if isinstance(profiles, list) else []):
        if not isinstance(prof, dict) or not prof.get("email"):
            continue
        uid = str(prof.get("user_id") or "")
        out.append({
            **prof,
            "aors": aors_by_user.get(uid, []),
        })
    return out


def _load_subscribers() -> list[dict[str, Any]]:
    subs: list[dict[str, Any]] = []
    raw_json = os.environ.get("CAIRN_SUBSCRIBERS_JSON", "").strip()
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, list):
                subs.extend(x for x in parsed if isinstance(x, dict) and x.get("email"))
        except json.JSONDecodeError:
            pass
    endpoint = os.environ.get("CAIRN_SUBSCRIBERS_ENDPOINT", "").strip()
    if endpoint.startswith("https://"):
        req = urllib.request.Request(endpoint, headers={"Accept": "application/json"})
        token = os.environ.get("CAIRN_SUBSCRIBERS_TOKEN", "").strip()
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            if isinstance(payload, list):
                subs.extend(x for x in payload if isinstance(x, dict) and x.get("email"))
            elif isinstance(payload, dict) and isinstance(payload.get("subscribers"), list):
                subs.extend(x for x in payload["subscribers"] if isinstance(x, dict) and x.get("email"))
    subs.extend(_load_supabase_subscribers())
    deduped: dict[str, dict[str, Any]] = {}
    for entry in subs:
        email = str(entry.get("email", "")).strip().lower()
        if "@" in email:
            deduped[email] = {**entry, "email": email}
    return list(deduped.values())


def _hash_email(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:16]


def _aor_matches_mover(aor: dict[str, Any], mover: dict[str, Any]) -> bool:
    countries = [str(c).strip().lower() for c in (aor.get("countries") or []) if str(c).strip()]
    keywords = [str(k).strip().lower() for k in (aor.get("keywords") or []) if str(k).strip()]
    if not countries and not keywords:
        return False
    blob = " ".join([
        str(mover.get("title") or ""),
        str(mover.get("hypothesis") or ""),
        str(mover.get("overview") or ""),
        " ".join(str(x) for x in (mover.get("regions") or [])),
        " ".join(str(x) for x in (mover.get("topics") or [])),
    ]).lower()
    return any(term in blob for term in countries + keywords)


def evaluate_threshold_matches(
    rollup: dict[str, Any],
    subscriber: dict[str, Any],
    prior_scores: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Return hypothesis shifts exceeding subscriber region/topic or custom AOR thresholds."""
    threshold = float(subscriber.get("threshold") or 0.20)
    sel_regions = set(subscriber.get("regions") or [])
    sel_topics = set(subscriber.get("topics") or [])
    user_aors = [a for a in (subscriber.get("aors") or []) if isinstance(a, dict) and a.get("alert_enabled", True)]
    prior = prior_scores or {}
    matches: list[dict[str, Any]] = []
    for mover in rollup.get("hypothesis_movers") or []:
        cid = mover.get("id") or ""
        cur = mover.get("current_score")
        prev = prior.get(cid, mover.get("prior_score"))
        if cur is None or prev is None:
            continue
        delta = round(float(cur) - float(prev), 3)

        matched_aor_names = [str(a.get("name") or "AOR") for a in user_aors if _aor_matches_mover(a, mover)]
        if matched_aor_names:
            # Custom AOR thresholds can be specified on 0..10 scale (>=1.0) or normalized 0..1 scale.
            best_thresh = min(
                (float(a.get("alert_threshold") or 1.5) / 10.0 if float(a.get("alert_threshold") or 1.5) > 1.0 else float(a.get("alert_threshold") or 0.20))
                for a in user_aors if _aor_matches_mover(a, mover)
            )
            if abs(delta) >= best_thresh:
                matches.append({**mover, "evaluated_prior": prev, "evaluated_delta": delta, "matched_aors": matched_aor_names})
                continue

        m_regions = set(mover.get("regions") or [])
        m_topics = set(mover.get("topics") or [])
        if sel_regions and "Global" not in sel_regions and not (m_regions & sel_regions):
            continue
        if sel_topics and not (m_topics & sel_topics):
            continue
        if abs(delta) >= threshold:
            matches.append({**mover, "evaluated_prior": prev, "evaluated_delta": delta})
    return matches


def _send_email(to_addr: str, subject: str, text_body: str, html_body: str) -> str:
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", smtp_user or "cairn-alerts@localhost").strip()
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()

    if smtp_host and smtp_user and smtp_pass:
        port = int(os.environ.get("SMTP_PORT", "587"))
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = smtp_from
        msg["To"] = to_addr
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        with smtplib.SMTP(smtp_host, port, timeout=20) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return "sent_smtp"

    if resend_key:
        data = json.dumps({
            "from": smtp_from,
            "to": [to_addr],
            "subject": subject,
            "text": text_body,
            "html": html_body,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=data,
            headers={
                "Authorization": f"Bearer {resend_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20):
            return "sent_resend"

    return "dry_run_no_credentials"


def main() -> int:
    parser = argparse.ArgumentParser(description="Send CAIRN weekly roll-up and threshold alerts.")
    parser.add_argument("--site", default="_site", help="Built site directory containing weekly_rollup.json")
    parser.add_argument("--mode", choices=["weekly-rollup", "threshold-alerts"], required=True)
    parser.add_argument("--state-file", default="", help="Optional JSON file storing prior hypothesis scores")
    parser.add_argument("--preview-dir", default="notification_previews", help="Output directory for dry-run previews")
    args = parser.parse_args()

    site = Path(args.site)
    rollup = json.loads((site / "weekly_rollup.json").read_text(encoding="utf-8"))
    prior_scores: dict[str, float] = {}
    state_path = Path(args.state_file) if args.state_file else None
    if state_path and state_path.exists():
        loaded = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            prior_scores = {k: float(v) for k, v in (loaded.get("scores") or {}).items() if isinstance(v, (int, float))}

    subscribers = _load_subscribers()
    preview_dir = Path(args.preview_dir)
    preview_dir.mkdir(parents=True, exist_ok=True)
    (preview_dir / "weekly_rollup_preview.html").write_text(render_email_html(rollup), encoding="utf-8")
    (preview_dir / "weekly_rollup_preview.txt").write_text(render_email_text(rollup), encoding="utf-8")

    results: list[dict[str, Any]] = []
    if args.mode == "weekly-rollup":
        for sub in subscribers:
            if not sub.get("weekly_rollup", True):
                continue
            status = _send_email(
                sub["email"],
                f"CAIRN Weekly Roll-Up ({rollup.get('period_end', '')})",
                render_email_text(rollup, sub),
                render_email_html(rollup, sub),
            )
            results.append({"subscriber": _hash_email(sub["email"]), "mode": "weekly-rollup", "status": status})
    else:
        for sub in subscribers:
            if not sub.get("alerts_enabled", True):
                continue
            hits = evaluate_threshold_matches(rollup, sub, prior_scores=prior_scores)
            if not hits:
                continue
            lines = [f"CAIRN Hypothesis Shift Alert ({len(hits)} matched your profile)", ""]
            for h in hits:
                lines.append(
                    f"• {h['title']}: shifted {h['evaluated_delta']:+.2f} "
                    f"(from {h['evaluated_prior']:+.2f} to {h['current_score']:+.2f}) — {h['url']}"
                )
            text_body = "\n".join(lines)
            html_body = "<br>".join(lines)
            status = _send_email(
                sub["email"],
                f"CAIRN Alert: {len(hits)} hypothesis shift(s) in your tracked regions",
                text_body,
                html_body,
            )
            results.append({"subscriber": _hash_email(sub["email"]), "mode": "threshold-alerts", "hits": len(hits), "status": status})

    if state_path:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        new_scores = {
            m["id"]: m["current_score"]
            for m in (rollup.get("hypothesis_movers") or [])
            if m.get("id") and isinstance(m.get("current_score"), (int, float))
        }
        state_path.write_text(json.dumps({"updated_at": rollup.get("generated_at"), "scores": new_scores}, indent=2), encoding="utf-8")

    print(json.dumps({"mode": args.mode, "subscribers": len(subscribers), "dispatches": results}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
