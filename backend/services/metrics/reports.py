"""Email reports: one snapshot of the dashboard's own figures per recipient and period, rendered and sent once."""
from __future__ import annotations

import html
import os
import secrets
from datetime import date
from typing import Optional

from services.metrics import repository as repo
from services.metrics import service as svc
from services.metrics import warnings as warn
from services.metrics.money import fmt
from services.metrics.tz import previous_month, today_local

AUDIENCES = {"founder": "Founder", "investor": "Investor", "team_lead": "Team lead"}
KINDS = {"weekly": "Weekly", "monthly": "Monthly"}
NOTE = {"stale": "Out of date", "mismatch": "Tools disagree", "partial": "Partly shown", "not_connected": "Not connected"}


def new_token() -> str:
    return secrets.token_urlsafe(32)


def period_key(kind: str, today: date) -> str:
    if kind == "monthly":
        return f"monthly:{previous_month(today):%Y-%m}"
    y, w, _ = today.isocalendar()
    return f"weekly:{y}-W{w:02d}"


def _fig(label: str, m: dict) -> dict:
    note = None if m["status"] == "ok" else f"{NOTE.get(m['status'], m['status'])}. {m.get('reason') or ''}".strip()
    return {"label": label, "metric": m["metric"], "value": m["value"], "display": m.get("display") or "Not available",
            "status": m["status"], "note": note, "trust": m.get("trust")}


def build(tenant: dict, audience: str, kind: str, today: Optional[date] = None) -> dict:
    """Same compute() the dashboard runs. Monthly = the finished previous month."""
    from routes.founder import _decisions, _headline
    base = today or today_local(repo.get_settings(tenant["id"])["timezone"])
    as_of = previous_month(base) if kind == "monthly" else base
    ctx = svc.Ctx(tenant, None, today=as_of)
    res = svc.compute(ctx)
    cur, month, t = ctx.currency, as_of.strftime("%B %Y"), res["target_minor"]
    rev, fc = res["revenue"], res["forecast"]
    figures = [_fig(f"Revenue in {month}" if kind == "monthly" else "Revenue so far", rev)]
    if kind == "weekly":
        figures.append(_fig("Forecast for the month", fc))
    figures.append({"label": "Target", "metric": "target", "value": t, "display": fmt(t, cur) if t else "Not set",
                    "status": "ok" if t else "not_connected", "note": None if t else "No target set for this month.",
                    "trust": "exact"})
    if kind == "monthly":
        head = (f"{month} closed at {rev['display']}" if rev["value"] is not None else f"No revenue data for {month}")
        if rev["value"] is not None and t:
            gap = t - rev["value"]
            head += f", {fmt(abs(gap), cur)} {'short of' if gap > 0 else 'above'} target"
        headline = {"title": head, "sub": None}
    else:
        headline = _headline(ctx, res)
        if audience == "investor":  # the sub-line names deals
            headline = {"title": headline["title"], "sub": None}
        if fc["status"] in ("stale", "mismatch"):
            headline = {**headline, "sub": " ".join(x for x in (headline.get("sub"), f"Check first: {fc['reason']}") if x)}
    figures += [_fig("Marketing return", res["marketing_return"]), _fig("New leads", res["leads"]),
                _fig("Open pipeline" + (" today" if kind == "monthly" else ""), res["open_pipeline"])]
    if audience != "investor":
        figures += [_fig("Ad spend", res["spend"]), _fig("Likely from open deals" + (" today" if kind == "monthly" else ""), res["likely_value"])]
    snap = {"audience": audience, "kind": kind, "as_of": as_of.isoformat(), "period": res["period"], "currency": cur,
            "workspace": tenant.get("name") or "Your workspace",
            "scope": "Whole business (B2B + B2C)" if ctx.mode == "hybrid" else ctx.mode.upper(), "is_demo": ctx.is_demo, "headline": headline,
            "figures": figures, "channels": [], "warnings": [], "decisions": []}
    if audience != "investor":
        snap["channels"] = [{"label": c["label"], "revenue": c["revenue"]["display"],
                             "spend": (c["spend"] or {}).get("display"), "return": c["return_display"]}
                            for c in res["channels"] if (c["revenue"]["minor"] or 0) or c["spend"]][:6]
        if kind == "weekly":
            snap["warnings"] = [{"title": w["title"], "detail": w["detail"], "severity": w["severity"]}
                                for w in warn.evaluate(ctx, res) if not w["held"]]
    if audience == "founder" and kind == "weekly":
        snap["decisions"] = [{"title": d["title"], "money": (d["money"] or {}).get("display")}
                             for d in _decisions(ctx, res)[:5]]
    return snap


def subject(snap: dict) -> str:
    pre = "[Sample data] " if snap["is_demo"] else ""
    what = "Monthly report" if snap["kind"] == "monthly" else "Weekly report"
    return f"{pre}{snap['workspace']} {what}: {snap['headline']['title']}"[:200]


def _e(x) -> str:
    return html.escape(str(x if x is not None else ""))


def render(snap: dict, unsubscribe_url: Optional[str] = None) -> str:
    rows = "".join(
        f"<tr><td style='padding:8px 12px;border-top:1px solid #e5e1d8;color:#6b665c'>{_e(f['label'])}</td>"
        f"<td style='padding:8px 12px;border-top:1px solid #e5e1d8;font-weight:600;text-align:right'>{_e(f['display'])}</td>"
        f"<td style='padding:8px 12px;border-top:1px solid #e5e1d8;color:#b4532a;font-size:12px'>{_e(f['note'])}</td></tr>"
        for f in snap["figures"])
    parts = [f"<div style='font-family:Georgia,serif;max-width:640px;margin:0 auto;color:#1f1d1a'>"]
    if snap["is_demo"]:
        parts.append("<p style='display:inline-block;border:1px dashed #6b665c;border-radius:12px;padding:2px 10px;"
                     "font-size:12px;color:#6b665c'>Sample data</p>")
    parts.append(f"<p style='color:#6b665c;font-size:13px;margin:0'>{_e(snap['workspace'])} · "
                 f"{_e(KINDS[snap['kind']])} report for {_e(AUDIENCES[snap['audience']].lower())}s · {_e(snap.get('scope'))} · as of {_e(snap['as_of'])}</p>")
    parts.append(f"<h1 style='font-size:24px;line-height:1.25;margin:8px 0'>{_e(snap['headline']['title'])}</h1>")
    if snap["headline"].get("sub"):
        parts.append(f"<p style='color:#6b665c'>{_e(snap['headline']['sub'])}</p>")
    parts.append(f"<table style='width:100%;border-collapse:collapse;font-family:Arial,sans-serif;font-size:14px'>{rows}</table>")
    if snap["warnings"]:
        items = "".join(f"<li style='margin:6px 0'><strong>{_e(w['title'])}</strong><br>"
                        f"<span style='color:#6b665c'>{_e(w['detail'])}</span></li>" for w in snap["warnings"])
        parts.append(f"<h2 style='font-size:16px;margin-top:24px;color:#b4532a'>Early warnings</h2>"
                     f"<ul style='font-family:Arial,sans-serif;font-size:14px;padding-left:18px'>{items}</ul>")
    if snap["channels"]:
        crow = "".join(f"<tr><td style='padding:6px 12px;border-top:1px solid #e5e1d8'>{_e(c['label'])}</td>"
                       f"<td style='padding:6px 12px;border-top:1px solid #e5e1d8;text-align:right'>{_e(c['revenue'])}</td>"
                       f"<td style='padding:6px 12px;border-top:1px solid #e5e1d8;text-align:right'>{_e(c['spend'] or '—')}</td>"
                       f"<td style='padding:6px 12px;border-top:1px solid #e5e1d8;text-align:right'>{_e(c['return'] or '—')}</td></tr>"
                       for c in snap["channels"])
        parts.append("<h2 style='font-size:16px;margin-top:24px'>Channels</h2><table style='width:100%;border-collapse:collapse;"
                     "font-family:Arial,sans-serif;font-size:13px'><tr style='color:#6b665c'><td style='padding:6px 12px'>Channel</td>"
                     "<td style='padding:6px 12px;text-align:right'>Revenue</td><td style='padding:6px 12px;text-align:right'>Spend</td>"
                     f"<td style='padding:6px 12px;text-align:right'>Return</td></tr>{crow}</table>")
    if snap["decisions"]:
        items = "".join(f"<li style='margin:4px 0'>{_e(d['title'])}{' · ' + _e(d['money']) if d['money'] else ''}</li>"
                        for d in snap["decisions"])
        parts.append(f"<h2 style='font-size:16px;margin-top:24px'>Waiting on you</h2>"
                     f"<ul style='font-family:Arial,sans-serif;font-size:14px;padding-left:18px'>{items}</ul>")
    parts.append("<p style='font-family:Arial,sans-serif;font-size:12px;color:#6b665c;margin-top:28px'>Every figure is the "
                 "same one shown on the founder dashboard at the time this report was made.")
    if unsubscribe_url:
        parts.append(f" <a href='{_e(unsubscribe_url)}' style='color:#6b665c'>Stop these emails</a>")
    parts.append("</p></div>")
    return "".join(parts)


def link(path: str, token: str) -> str:
    return f"{os.environ['FRONTEND_URL'].rstrip('/')}/api/founder/reports/{path}?token={token}"


def _send(to: str, subj: str, body: str, purpose: str):
    from email_delivery import send_email_safe
    return send_email_safe(to_email=to, subject=subj, html=body, purpose=purpose)


def send_scheduled(tenant: dict, recipient: dict, kind: str, today: date) -> Optional[str]:
    """Once per recipient and period. Returns the delivery status, or None if already sent/in progress."""
    tid, key = tenant["id"], period_key(kind, today)
    q = {"recipient_id": recipient["id"], "period_key": key}
    old = repo.find_one(tid, "fd_report_sends", q)
    if old and (old.get("attempts") or 0) >= 3:
        return None
    if not repo.claim(tid, "fd_report_sends", q, {**q, "status": "sending", "email": recipient["email"],
                                                  "audience": recipient["audience"], "kind": kind,
                                                  "started_at": repo.now_iso()}):
        return None
    snap = build(tenant, recipient["audience"], kind, today)
    subj = subject(snap)
    result = _send(recipient["email"], subj, render(snap, link("unsubscribe", recipient["unsubscribe_token"])), "founder_report")
    repo.update(tid, "fd_report_sends", q, {"status": "sent" if result.delivered else "failed", "subject": subj,
                                            "delivery_status": result.delivery_status, "snapshot": snap,
                                            "finished_at": repo.now_iso()})
    return result.delivery_status


def send_confirmation(tenant: dict, recipient: dict, added_by: str):
    body = (f"<div style='font-family:Arial,sans-serif;max-width:560px'><p>{_e(added_by)} added you to receive the "
            f"{_e(KINDS[recipient['frequency']].lower())} {_e(AUDIENCES[recipient['audience']].lower())} report for "
            f"{_e(tenant.get('name') or 'their workspace')}.</p><p>Nothing is sent until you confirm.</p>"
            f"<p><a href='{_e(link('confirm', recipient['confirm_token']))}'>Yes, send me these reports</a></p>"
            f"<p style='font-size:12px;color:#6b665c'>Not expecting this? Ignore it and you will not hear from us.</p></div>")
    return _send(recipient["email"], f"Confirm reports from {tenant.get('name') or 'ARIA'}", body, "founder_report_confirm")


def send_alerts(tenant: dict, recipients: list, rows: list) -> int:
    if not rows:
        return 0
    items = "".join(f"<li style='margin:8px 0'><strong>{_e(w['title'])}</strong><br><span style='color:#6b665c'>"
                    f"{_e(w['detail'])}</span></li>" for w in rows)
    sent = 0
    for r in recipients:
        body = (f"<div style='font-family:Arial,sans-serif;max-width:560px'><p style='color:#6b665c'>"
                f"{_e(tenant.get('name'))} · early warning</p><ul style='padding-left:18px'>{items}</ul>"
                f"<p style='font-size:12px;color:#6b665c'>Same figures as your founder dashboard. "
                f"<a href='{_e(link('unsubscribe', r['unsubscribe_token']))}'>Stop these emails</a></p></div>")
        if _send(r["email"], f"Early warning: {rows[0]['title']}"[:200], body, "founder_warning").delivered:
            sent += 1
    return sent
