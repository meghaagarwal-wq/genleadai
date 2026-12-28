"""Founder dashboard API (1A-1): Today, Channels, Pipeline, Sources, records, CSV import, settings."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from deps import db, get_current_user
from routes.tenants import require_tenant_role
from services.connectors import csv_import
from services.metrics import calc, definitions, tz as tzlib
from services.metrics import repository as repo
from services.metrics import service as svc
from services.metrics.money import fmt, money
from services.metrics.narrate import explain

router = APIRouter(prefix="/api/founder", tags=["founder"])
VIEW = require_tenant_role(["owner", "admin", "member", "viewer"])
ADMIN = require_tenant_role(["owner", "admin"])
OWNER = require_tenant_role(["owner"])
MAX_CSV = 5 * 1024 * 1024


def _month_name(ctx) -> str:
    return ctx.today.strftime("%B")


# ── context + settings ─────────────────────────────────────────────
@router.get("/context")
def context(tenant: dict = Depends(VIEW)):
    ctx = svc.Ctx(tenant)
    if ctx.is_demo and not repo.find_one(ctx.tenant_id, "fd_targets", {"month": ctx.today.strftime("%Y-%m")}):
        from services.metrics import demo_seed
        demo_seed.seed(ctx.today)  # sample data follows the calendar; demo workspace only
    role = tenant.get("_member_role", "member")
    return {"role": role, "mode": ctx.mode, "view": ctx.view, "currency": ctx.currency, "is_demo": ctx.is_demo,
            "settings": ctx.settings, "today": ctx.today.isoformat(),
            "tabs": ["today", "channels", "pipeline"] + (["sources"] if role in ("owner", "admin") else []),
            "can_edit": role in ("owner", "admin"), "can_export_all": role == "owner"}


class SettingsIn(BaseModel):
    enabled: Optional[bool] = None
    timezone: Optional[str] = None
    confirm_timezone: Optional[bool] = None
    mismatch_threshold_pct: Optional[float] = None
    reporting_currency: Optional[str] = None
    scalable_channels: Optional[list] = None


@router.post("/settings")
def save_settings(body: SettingsIn, tenant: dict = Depends(ADMIN)):
    cur = repo.get_settings(tenant["id"])
    patch = {}
    if body.timezone is not None:
        if not tzlib.valid_tz(body.timezone):
            raise HTTPException(400, "Unknown time zone")
        if body.timezone != cur["timezone"]:
            patch["timezone"] = body.timezone
    if body.confirm_timezone:
        patch["timezone_confirmed"] = True
    if body.mismatch_threshold_pct is not None:
        if not 0 < body.mismatch_threshold_pct <= 20:
            raise HTTPException(400, "Threshold must be between 0 and 20%")
        patch["mismatch_threshold_pct"] = body.mismatch_threshold_pct
    if body.reporting_currency:
        patch["reporting_currency"] = body.reporting_currency.upper()[:3]
    if body.scalable_channels is not None:
        patch["scalable_channels"] = [str(c) for c in body.scalable_channels][:30]
    if body.enabled is not None:
        if body.enabled and not (cur["timezone_confirmed"] or patch.get("timezone_confirmed")):
            raise HTTPException(400, "Confirm the workspace time zone before turning the founder dashboard on.")
        patch["enabled"] = body.enabled
    return repo.save_settings(tenant["id"], patch) if patch else cur


# ── Today ──────────────────────────────────────────────────────────
def _headline(ctx, res) -> dict:
    f, t = res["forecast"], res["target_minor"]
    if f["value"] is None:
        return {"title": f"Nothing to forecast for {_month_name(ctx)} yet", "sub": f["reason"]}
    head = f"{_month_name(ctx)} is heading for {f['display']}"
    if not t:
        return {"title": head, "sub": "Set a monthly target to see how far off it you are."}
    gap = t - f["value"]
    if gap > 0:
        title = f"{head}, {fmt(gap, ctx.currency)} short of target"
        closers = calc.gap_closers(res["revenue"]["value"] or 0, t, res["due_deals"])
        names = [d["name"] for d in closers]
        if names:
            joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
            sub = f"Closing {joined} before month end would put you above it."
        else:
            sub = "Open deals due this month would not close the gap even at full value."
        return {"title": title, "sub": sub, "gap_closers": [d["source_id"] for d in closers]}
    return {"title": f"{head}, {fmt(-gap, ctx.currency)} above target", "sub": None}


def _chart(ctx, res) -> list:
    rows = res["refs"]["revenue"]["rows"]
    by_day: dict = {}
    for r in rows:
        d = r.get("_won_local") or r.get("_local_date")
        by_day[d] = by_day.get(d, 0) + r["_revenue_minor"]
    out, run = [], 0
    for i in range(ctx.period["days_in_month"]):
        d = (date.fromisoformat(ctx.period["from"]) + timedelta(days=i)).isoformat()
        if d <= ctx.period["to"]:
            run += by_day.get(d, 0)
        out.append({"date": d, "actual_minor": run if d <= ctx.period["to"] else None})
    return out


def _decisions(ctx, res) -> list:
    if ctx.view == "b2c":
        return []
    data = res["data"]
    states = {s["key"]: s for s in repo.find(ctx.tenant_id, "fd_decision_state")}
    out = []
    acts_by: dict = {}
    for a in sorted(data["acts"], key=lambda a: a.get("_local_date") or ""):
        acts_by.setdefault(a.get("deal_id"), []).append(a)
    stuck = {d["source_id"]: d for d in calc.stuck_deals(data["deals"], data["acts"], ctx.today.isoformat())}
    for d in data["deals"]:
        if d.get("status") != "open":
            continue
        last = (acts_by.get(d["source_id"]) or [None])[-1]
        if last and last.get("direction") == "inbound":
            waited = (ctx.today - date.fromisoformat(last["_local_date"])).days
            title, reason = f"{d['name']} is waiting for your reply", f"Their last message has waited {waited} days."
        elif d["source_id"] in stuck:
            title, reason = f"{d['name']} needs a next step", "; ".join(stuck[d["source_id"]]["_reasons"]).capitalize() + "."
        else:
            continue
        out.append({"key": f"deal:{d['source_id']}", "kind": "deal", "title": title, "reason": reason,
                    "money": money(int(d["value_minor"]), ctx.currency), "stage": d.get("stage"),
                    "expected": d.get("expected_close"), "contact_email": d.get("lead_email"),
                    "draft": {"subject": f"Next steps for {d.get('company') or d['name']}",
                              "body": "Hi,\n\nI wanted to check where things stand on your side and what you need "
                                      "from us to move forward.\n\nWould a short call this week help?\n\nBest,"}})
    week_ago = (ctx.today - timedelta(days=7)).isoformat()
    deal_keys = {(x.get("lead_email") or "").lower() for x in data["deals"]}
    for lead in data["leads"]:
        if (lead.get("icp_score") or 0) >= 85 and (lead.get("_local_date") or "") >= week_ago \
                and (lead.get("email") or "").lower() not in deal_keys:
            out.append({"key": f"lead:{lead['source']}:{lead['source_id']}", "kind": "lead",
                        "title": f"New hot lead: {lead.get('name') or lead.get('email')}",
                        "reason": f"{lead.get('icp_score')}% match to your ideal customer.", "money": None,
                        "contact_email": lead.get("email"),
                        "draft": {"subject": "Quick question", "body": "Hi,\n\nThanks for your interest. Would it help "
                                  "to see how teams like yours use us?\n\nBest,"}})
    today = ctx.today.isoformat()
    out = [d for d in out if (states.get(d["key"]) or {}).get("snoozed_until", "") < today
           and not (states.get(d["key"]) or {}).get("done")]
    return sorted(out, key=lambda d: -((d["money"] or {}).get("minor") or 0))


@router.get("/today")
def today(view: Optional[str] = None, tenant: dict = Depends(VIEW)):
    ctx = svc.Ctx(tenant, view)
    res = svc.compute(ctx)
    svc.save_snapshots(res)
    role = tenant.get("_member_role")
    cash = {"metric": "cash_runway", "value": None, "status": "not_connected",
            "reason": "Connect your accounting or bank data (coming in Phase 3).", "visible": role in ("owner", "admin")}
    delivery = {"metric": "delivery_at_risk", "value": None, "status": "not_connected",
                "reason": "Connect your project tool (coming in Phase 3)."}
    return {"headline": _headline(ctx, res), "revenue": res["revenue"], "forecast": res["forecast"],
            "target": money(res["target_minor"], ctx.currency) if res["target_minor"] else None,
            "chart": _chart(ctx, res), "key_numbers": {"marketing_return": res["marketing_return"],
                                                        "likely_value": res["likely_value"], "cash_runway": cash,
                                                        "delivery": delivery},
            "decisions": _decisions(ctx, res), "flags": res["flags"], "is_demo": ctx.is_demo}


@router.get("/today/explain")
def today_explain(view: Optional[str] = None, tenant: dict = Depends(VIEW)):
    ctx = svc.Ctx(tenant, view)
    res = svc.compute(ctx)
    f, r = res["forecast"], res["revenue"]
    if f["value"] is None or not res["target_minor"]:
        return {"text": None, "source": None}
    gap = res["target_minor"] - f["value"]
    figures = {"revenue_so_far": r["value"], "forecast": f["value"], "target": res["target_minor"], "gap": gap}
    display = {"revenue_so_far": r["display"], "forecast": f["display"], "target": fmt(res["target_minor"], ctx.currency),
               "gap": fmt(abs(gap), ctx.currency)}
    template = "You have booked {{revenue_so_far}} so far against a target of {{target}}."
    return explain(figures, display, "Explain in one sentence where the month stands against target.", template)


class DecisionAction(BaseModel):
    key: str
    action: str
    subject: Optional[str] = None
    body: Optional[str] = None
    days: int = 3


@router.post("/decisions/act")
async def act_on_decision(body: DecisionAction, tenant: dict = Depends(ADMIN), user: dict = Depends(get_current_user)):
    ctx = svc.Ctx(tenant)
    if body.action == "snooze":
        until = (ctx.today + timedelta(days=max(1, min(body.days, 30)))).isoformat()
        repo.update(ctx.tenant_id, "fd_decision_state", {"key": body.key}, {"key": body.key, "snoozed_until": until},
                    upsert=True)
        return {"ok": True, "snoozed_until": until}
    if body.action != "approve":
        raise HTTPException(400, "action must be approve or snooze")
    if ctx.is_demo:
        raise HTTPException(409, "Sample data: nothing is sent from the demo workspace.")
    from starlette.concurrency import run_in_threadpool
    decisions = await run_in_threadpool(lambda: _decisions(ctx, svc.compute(ctx)))
    decision = next((d for d in decisions if d["key"] == body.key), None)
    if not decision:
        raise HTTPException(404, "Decision not found")
    email = (decision.get("contact_email") or "").lower()
    lead = db["pt_leads"].find_one({"tenant_id": ctx.tenant_id, "email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}},
                                   {"_id": 0, "id": 1}) if email else None
    if not lead:
        raise HTTPException(409, "This contact is not in ARIA yet, so ARIA cannot send to them. Add the contact first.")
    doc = {"tenant_id": ctx.tenant_id, "lead_id": lead["id"], "channel": "email", "status": "awaiting_owner_approval",
           "subject": (body.subject or decision["draft"]["subject"])[:200], "body": (body.body or decision["draft"]["body"])[:5000],
           "source": "founder_dashboard", "decision_key": body.key, "created_at": repo.now_iso(),
           "created_by": user.get("email")}
    ins = db["pending_outreach"].insert_one(dict(doc))
    from routes.approvals import approve as queue_approve
    sent = await queue_approve(str(ins.inserted_id), current_user={**user, "tenant_id": ctx.tenant_id})
    repo.update(ctx.tenant_id, "fd_decision_state", {"key": body.key}, {"key": body.key, "done": True}, upsert=True)
    return {"ok": True, "approval_id": str(ins.inserted_id), "result": sent}


# ── Channels ───────────────────────────────────────────────────────
def _channels_title(ctx, chans) -> str:
    total_spend = sum((c["spend"] or {}).get("minor") or 0 for c in chans)
    losing = [c for c in chans if c["spend"] and c["return"] is not None and c["return"] < 1
              and (c["spend"]["minor"] or 0) >= 0.05 * total_spend]
    if losing:
        worst = min(losing, key=lambda c: c["return"])
        return f"You are losing money on {worst['label']}"
    ranked = [c for c in chans if c["return"] is not None]
    if ranked:
        return f"{max(ranked, key=lambda c: c['return'])['label']} brings back the most for each {ctx.currency} spent"
    return "Add spend and revenue to compare your channels"


@router.get("/channels")
def channels(view: Optional[str] = None, tenant: dict = Depends(VIEW)):
    ctx = svc.Ctx(tenant, view)
    month = svc.compute(ctx)
    q90 = svc.compute(ctx, svc.last_90(ctx))
    return {"title": _channels_title(ctx, month["channels"]), "month": month["channels"], "last_90": q90["channels"],
            "revenue": month["revenue"], "spend": month["spend"], "marketing_return": month["marketing_return"],
            "adds_up": month["channel_sum_minor"] == (month["revenue"]["value"] or 0),
            "assumption": "Estimated. Added spend earns half of what that channel earns today, because returns drop as you scale."}


@router.get("/channels/simulate")
def simulate(from_channel: str, to_channel: str, amount_minor: int = Query(..., gt=0), view: Optional[str] = None,
             tenant: dict = Depends(VIEW)):
    ctx = svc.Ctx(tenant, view)
    chans = {c["channel"]: c for c in svc.compute(ctx)["channels"]}
    f, t = chans.get(from_channel), chans.get(to_channel)
    if not f or not t or not f["spend"]:
        raise HTTPException(400, "Pick two channels with spend")
    if not t["scalable"]:
        raise HTTPException(400, f"{t['label']} is not a channel you can buy more of.")
    if amount_minor > (f["spend"]["minor"] or 0):
        raise HTTPException(400, "Amount is more than that channel's spend")
    est = calc.simulate_move(f, t, amount_minor)
    return {"estimated_change": money(est, ctx.currency), "trust": "estimated",
            "assumption": "Added spend earns half of that channel's current return; moved spend loses its current return."}


# ── Pipeline ───────────────────────────────────────────────────────
@router.get("/pipeline")
def pipeline(view: Optional[str] = None, tenant: dict = Depends(VIEW)):
    ctx = svc.Ctx(tenant, view)
    res = svc.compute(ctx)
    data = res["data"]
    if ctx.view == "b2c":
        return _pipeline_b2c(ctx, res)
    deals = sorted(res["refs"]["likely_value"]["rows"], key=lambda d: str(d.get("expected_close") or "9999"))
    rows = [{"id": d["source_id"], "name": d["name"], "stage": d["stage"], "value": money(int(d["value_minor"]), ctx.currency),
             "probability": d.get("probability"), "probability_given": d.get("probability_given", True),
             "likely": money(d["_likely_minor"], ctx.currency), "expected": d.get("expected_close"),
             "next_step": d.get("next_step") or None} for d in deals]
    stuck = calc.stuck_deals(data["deals"], data["acts"], ctx.today.isoformat())
    people = res["refs"]["leads"]["rows"]
    qrate = calc.qualify_rate(people)
    lv, op = res["likely_value"], res["open_pipeline"]
    title = f"{lv['display']} is likely from {op['display']} open" if lv["value"] is not None else "No open deals yet"
    return {"title": title, "open_pipeline": op, "likely_value": lv, "deals": rows,
            "funnel": calc.funnel(res["leads"]["value"] or 0, data["hist"], ctx.period),
            "funnel_tracked": bool(data["hist"]),
            "stuck": [{"id": d["source_id"], "name": d["name"], "value": money(int(d["value_minor"]), ctx.currency),
                       "reasons": d["_reasons"], "activity": d["_activity"]} for d in stuck],
            "qualify_rate": [{"channel": k, "label": calc.label(k), **v} for k, v in qrate.items()]}


def _pipeline_b2c(ctx, res) -> dict:
    tx = res["data"]["tx"]
    month_tx = [t for t in tx if tzlib.in_period(t.get("_local_date"), ctx.period)]
    unfinished = [t for t in month_tx if t.get("kind") == "order" and t.get("status") in ("pending", "abandoned", "unpaid")]
    paid = [t for t in tx if t.get("kind") == "order" and t.get("status") == "paid"]
    by_cust: dict = {}
    for t in paid:
        k = (t.get("customer_email") or t.get("customer_phone") or "").lower()
        if k:
            by_cust.setdefault(k, []).append(t["_local_date"])
    due = []
    for k, dates in by_cust.items():
        dates = sorted(dates)
        if len(dates) >= 2:
            gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in zip(dates, dates[1:])]
            nxt = date.fromisoformat(dates[-1]) + timedelta(days=sorted(gaps)[len(gaps) // 2])
            if nxt <= ctx.today:
                due.append({"customer": k, "last_order": dates[-1], "due_since": nxt.isoformat()})
    orders = len({t["source_id"] for t in month_tx if t.get("kind") == "order" and t.get("status") == "paid"})
    return {"title": f"{len(unfinished)} unfinished checkouts this month" if month_tx else "No orders yet",
            "funnel": [{"stage": "leads", "count": res["leads"]["value"] or 0}, {"stage": "orders", "count": orders}],
            "unfinished": [{"id": t["source_id"], "amount": money(int(t["amount_minor"]), ctx.currency),
                            "date": t["_local_date"]} for t in unfinished],
            "reorder_due": due, "leads": res["leads"]}


# ── Sources ────────────────────────────────────────────────────────
@router.get("/sources")
def sources(tenant: dict = Depends(ADMIN)):
    ctx = svc.Ctx(tenant)
    res = svc.compute(ctx)
    defs = definitions.current(ctx.tenant_id)
    fresh = res["data"]["fresh"]
    shown = {"revenue": res["revenue"], "leads": res["leads"], "marketing_return": res["marketing_return"],
             "ad_spend": res["spend"], "open_pipeline": res["open_pipeline"], "likely_value": res["likely_value"],
             "forecast": res["forecast"]}
    metrics = []
    for key, d in defs.items():
        m = shown.get(key) or shown.get(key.replace("_b2b", "").replace("_b2c", ""))
        metrics.append({"metric": key, "meaning": d["meaning"], "trust": d["trust"], "version": d["version"],
                        "approved_by": d.get("approved_by"), "approved_at": d.get("approved_at"),
                        "sources": (m or {}).get("sources") or [{"name": n} for n in d["source_priority"]],
                        "status": (m or {}).get("status"), "last_checked_at": (m or {}).get("last_checked_at")})
    disagree = [r for r in repo.find(ctx.tenant_id, "fd_reconciliations", {"period": ctx.today.strftime("%Y-%m")})
                if r.get("result") == "mismatch"]
    for st in res["data"]["source_totals"]:
        if st["metric"] == "leads" and st.get("count") is not None:
            aria = len([p for p in res["refs"]["leads"]["rows"] if svc.source_name(p.get("source")) == st["source"]
                        or p.get("channel") == calc.founder_channel(st["source"])])
            if aria != st["count"]:
                disagree.append({"metric": "leads", "source": st["source"], "source_total": st["count"],
                                 "aria_total": aria, "reason": st.get("reason") or "Repeat submissions with the same "
                                 "email or phone are counted once by ARIA."})
    for r in disagree:
        if r["metric"] == "revenue":
            r["source_display"], r["aria_display"] = fmt(r["source_total"], ctx.currency), fmt(r["aria_total"], ctx.currency)
    return {"title": "Every number has one definition" if not disagree else f"{len(disagree)} place(s) where your tools disagree",
            "metrics": metrics, "disagreements": disagree, "syncs": list(fresh.values()),
            "imports": repo.find(ctx.tenant_id, "fd_import_batches", sort=[("at", -1)], limit=30),
            "settings": ctx.settings}


class DefinitionIn(BaseModel):
    meaning: str
    source_priority: list = []


@router.post("/definitions/{metric}/approve")
def approve_definition(metric: str, version: int, tenant: dict = Depends(ADMIN), user: dict = Depends(get_current_user)):
    if not definitions.approve(tenant["id"], metric, version, user.get("email")):
        raise HTTPException(404, "Definition not found")
    return {"ok": True}


@router.post("/definitions/{metric}")
def edit_definition(metric: str, body: DefinitionIn, tenant: dict = Depends(ADMIN)):
    if metric not in definitions.current(tenant["id"]):
        raise HTTPException(404, "Definition not found")
    return definitions.new_version(tenant["id"], metric, body.meaning, body.source_priority)


@router.post("/sync")
def sync_now(tenant: dict = Depends(ADMIN)):
    n = svc.sync_aria_leads(tenant["id"])
    ctx = svc.Ctx(tenant)
    svc.save_snapshots(svc.compute(ctx))
    return {"ok": True, "aria_leads": n}


# ── records behind a number ────────────────────────────────────────
_COLS = ["source", "source_id", "name", "company", "stage", "status", "email", "channel", "_credited_to",
         "_credit_reason", "_local_date", "_won_local", "expected_close", "probability", "currency", "campaign"]


@router.get("/records")
def records(ref: str, view: Optional[str] = None, period: str = "month", format: str = "json", tenant: dict = Depends(VIEW)):
    ctx = svc.Ctx(tenant, view)
    res = svc.compute(ctx, svc.last_90(ctx) if period == "90d" else None)
    item = res["refs"].get(ref)
    if item is None:
        raise HTTPException(404, "Unknown number")
    key = item["amount_key"]
    rows = [{**{c: r.get(c) for c in _COLS if r.get(c) is not None},
             **({"amount_minor": r.get(key), "amount": fmt(r.get(key), ctx.currency)} if key else {})}
            for r in item["rows"]]
    total = sum(r["amount_minor"] for r in rows) if key else len(rows)
    if total != item["total"]:
        raise HTTPException(500, "Records do not add up to the number shown")
    if format == "csv":
        buf = io.StringIO()
        cols = sorted({k for r in rows for k in r})
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{ref.replace(":", "_")}.csv"'})
    return {"ref": ref, "rows": rows, "total": total, "display": fmt(total, ctx.currency) if key else str(total)}


@router.get("/export")
def export_all(tenant: dict = Depends(OWNER)):
    body = json.dumps(repo.export_all(tenant["id"]), default=str)
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="founder_dashboard_export.json"'})


# ── targets + CSV import ───────────────────────────────────────────
class TargetIn(BaseModel):
    month: str
    amount: str
    currency: Optional[str] = None


@router.post("/targets")
def set_target(body: TargetIn, tenant: dict = Depends(ADMIN)):
    from services.metrics.money import to_minor
    minor = to_minor(body.amount)
    if minor is None or minor <= 0 or len(body.month) != 7:
        raise HTTPException(400, "Give a month like 2026-12 and a positive amount")
    ctx = svc.Ctx(tenant)
    repo.upsert_many(tenant["id"], "fd_targets", [{"source": "manual", "month": body.month, "metric": "revenue",
                                                   "amount_minor": minor, "currency": body.currency or ctx.currency,
                                                   "is_demo": ctx.is_demo}])
    return {"ok": True, "target": money(minor, body.currency or ctx.currency)}


async def _read(file: UploadFile) -> bytes:
    content = await file.read()
    if len(content) > MAX_CSV:
        raise HTTPException(413, "CSV is larger than 5 MB")
    return content


@router.get("/import/types")
def import_types(tenant: dict = Depends(ADMIN)):
    return {k: [{"field": f, "required": s[0], "kind": s[1]} for f, s in v[1].items()] for k, v in csv_import.TYPES.items()}


@router.post("/import/preview")
async def import_preview(kind: str = Form(...), file: UploadFile = File(...), mapping: str = Form(""),
                         date_format: str = Form("YYYY-MM-DD"), tenant: dict = Depends(ADMIN)):
    ctx = svc.Ctx(tenant)
    try:
        parsed = csv_import.parse(kind, await _read(file), json.loads(mapping) if mapping else None, date_format, ctx.currency)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {**{k: parsed[k] for k in ("headers", "mapping", "missing_fields", "errors", "row_count")},
            "preview": parsed["rows"][:20], "valid_rows": len(parsed["rows"])}


@router.post("/import/commit")
async def import_commit(kind: str = Form(...), file: UploadFile = File(...), mapping: str = Form(""),
                        date_format: str = Form("YYYY-MM-DD"), tenant: dict = Depends(ADMIN),
                        user: dict = Depends(get_current_user)):
    ctx = svc.Ctx(tenant)
    try:
        parsed = csv_import.parse(kind, await _read(file), json.loads(mapping) if mapping else None, date_format, ctx.currency)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if parsed["missing_fields"]:
        raise HTTPException(400, f"Map these columns first: {', '.join(parsed['missing_fields'])}")
    if not parsed["rows"]:
        raise HTTPException(400, "No valid rows to import")
    for r in parsed["rows"]:
        r["is_demo"] = ctx.is_demo
    return {**csv_import.commit(tenant["id"], kind, parsed, user.get("email"), file.filename or "upload.csv"),
            "row_errors": parsed["errors"][:200]}


@router.post("/import/{batch_id}/undo")
def import_undo(batch_id: str, tenant: dict = Depends(ADMIN)):
    out = csv_import.undo(tenant["id"], batch_id)
    if not out:
        raise HTTPException(404, "Import not found")
    return out
