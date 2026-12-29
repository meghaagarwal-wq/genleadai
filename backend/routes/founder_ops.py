"""Founder dashboard Phase 2 + 1B: email reports, early-warning alerts, HubSpot read-only connection, and their schedule."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field

from deps import db, get_current_user
from routes.tenants import require_tenant_role
from security.encryption import encrypt
from services.connectors import hubspot as hs
from services.metrics import reports as rep
from services.metrics import repository as repo
from services.metrics import service as svc
from services.metrics import warnings as warn

router = APIRouter(prefix="/api/founder", tags=["founder-ops"])
ADMIN = require_tenant_role(["owner", "admin"])
DEMO_MSG = "Sample data: nothing is sent or connected from the demo workspace."
PUBLIC_FIELDS = ("id", "email", "name", "audience", "frequency", "status", "alerts", "added_by", "created_at",
                 "confirmed_at", "unsubscribed_at")


def _public(r: dict) -> dict:
    return {k: r.get(k) for k in PUBLIC_FIELDS}


def _not_demo(tenant: dict) -> None:
    if tenant["id"] == svc.DEMO_TENANT:
        raise HTTPException(409, DEMO_MSG)


# ── email reports ──────────────────────────────────────────────────
class RecipientIn(BaseModel):
    email: EmailStr
    name: Optional[str] = Field(None, max_length=80)
    audience: str
    frequency: str = "weekly"


class RecipientPatch(BaseModel):
    audience: Optional[str] = None
    frequency: Optional[str] = None
    alerts: Optional[bool] = None


def _check(audience: Optional[str], frequency: Optional[str]) -> None:
    if audience is not None and audience not in rep.AUDIENCES:
        raise HTTPException(400, "audience must be founder, investor or team_lead")
    if frequency is not None and frequency not in rep.KINDS:
        raise HTTPException(400, "frequency must be weekly or monthly")


@router.get("/reports")
def reports_home(tenant: dict = Depends(ADMIN)):
    tid = tenant["id"]
    sends = repo.find(tid, "fd_report_sends", sort=[("started_at", -1)], limit=30)
    return {"recipients": [_public(r) for r in repo.find(tid, "fd_report_recipients", sort=[("created_at", 1)])],
            "sends": [{k: s.get(k) for k in ("email", "audience", "kind", "period_key", "status", "delivery_status",
                                             "subject", "started_at", "attempts")} for s in sends],
            "schedule": {"weekly": "Mondays at 08:00, month to date", "monthly": "The 1st at 08:00, the month just finished",
                         "timezone": repo.get_settings(tid)["timezone"]},
            "is_demo": tid == svc.DEMO_TENANT}


@router.post("/reports/recipients")
def add_recipient(body: RecipientIn, tenant: dict = Depends(ADMIN), user: dict = Depends(get_current_user)):
    _check(body.audience, body.frequency)
    _not_demo(tenant)
    tid, email = tenant["id"], body.email.lower()
    if repo.find_one(tid, "fd_report_recipients", {"email": email}):
        raise HTTPException(409, "This person is already on the list.")
    if len(repo.find(tid, "fd_report_recipients")) >= 50:
        raise HTTPException(400, "Up to 50 recipients per workspace.")
    is_self = email == (user.get("email") or "").lower()
    doc = {"id": f"rcp_{uuid.uuid4().hex[:12]}", "email": email, "name": body.name, "audience": body.audience,
           "frequency": body.frequency, "status": "active" if is_self else "pending_confirmation",
           "alerts": body.audience == "founder", "confirm_token": rep.new_token(), "unsubscribe_token": rep.new_token(),
           "added_by": user.get("email"), "created_at": repo.now_iso(), "confirmed_at": repo.now_iso() if is_self else None}
    repo.insert(tid, "fd_report_recipients", doc)
    delivery = None
    if not is_self:
        delivery = rep.send_confirmation(tenant, doc, user.get("email") or "A teammate").delivery_status
    return {"recipient": _public(doc), "confirmation": delivery}


@router.patch("/reports/recipients/{rid}")
def edit_recipient(rid: str, body: RecipientPatch, tenant: dict = Depends(ADMIN)):
    _check(body.audience, body.frequency)
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    if not repo.find_one(tenant["id"], "fd_report_recipients", {"id": rid}):
        raise HTTPException(404, "Recipient not found")
    if patch:
        repo.update(tenant["id"], "fd_report_recipients", {"id": rid}, patch)
    return {"recipient": _public(repo.find_one(tenant["id"], "fd_report_recipients", {"id": rid}))}


@router.delete("/reports/recipients/{rid}")
def remove_recipient(rid: str, tenant: dict = Depends(ADMIN)):
    if not repo.delete(tenant["id"], "fd_report_recipients", {"id": rid}):
        raise HTTPException(404, "Recipient not found")
    return {"ok": True}


@router.get("/reports/preview")
def preview(audience: str = "founder", kind: str = "weekly", tenant: dict = Depends(ADMIN)):
    _check(audience, kind)
    snap = rep.build(tenant, audience, kind)
    return {"subject": rep.subject(snap), "html": rep.render(snap), "snapshot": snap}


class TestSendIn(BaseModel):
    audience: str = "founder"
    kind: str = "weekly"


@router.post("/reports/send-test")
def send_test(body: TestSendIn, tenant: dict = Depends(ADMIN), user: dict = Depends(get_current_user)):
    _check(body.audience, body.kind)
    _not_demo(tenant)
    snap = rep.build(tenant, body.audience, body.kind)
    r = rep._send(user["email"], "[Test] " + rep.subject(snap), rep.render(snap), "founder_report_test")
    return {"delivered": r.delivered, "delivery_status": r.delivery_status, "to": user["email"]}


def _page(title: str, msg: str) -> HTMLResponse:
    return HTMLResponse(f"<!doctype html><meta name=viewport content='width=device-width'><title>{rep._e(title)}</title>"
                        f"<div style='font-family:Arial,sans-serif;max-width:480px;margin:15vh auto;padding:0 20px'>"
                        f"<h1 style='font-size:22px'>{rep._e(title)}</h1><p style='color:#555'>{rep._e(msg)}</p></div>")


@router.get("/reports/confirm", response_class=HTMLResponse)
def confirm_page(token: str):
    """Shows a button; mail scanners that open links do not confirm anyone."""
    r = repo.find_by_token("fd_report_recipients", "confirm_token", token)
    if not r:
        return _page("Link not valid", "This confirmation link is not valid any more.")
    return HTMLResponse(f"<!doctype html><meta name=viewport content='width=device-width'><title>Confirm reports</title>"
                        f"<div style='font-family:Arial,sans-serif;max-width:480px;margin:15vh auto;padding:0 20px'>"
                        f"<h1 style='font-size:22px'>Get these reports?</h1><p style='color:#555'>"
                        f"{rep._e(rep.KINDS[r['frequency']])} report for {rep._e(r['email'])}.</p>"
                        f"<form method='post'><input type='hidden' name='token' value='{rep._e(token)}'>"
                        f"<button style='padding:10px 18px;border-radius:20px;border:0;background:#1f4d3a;color:#fff'>"
                        f"Yes, send me these reports</button></form></div>")


@router.post("/reports/confirm", response_class=HTMLResponse)
def confirm(token: str = Form(...)):
    r = repo.find_by_token("fd_report_recipients", "confirm_token", token)
    if not r:
        return _page("Link not valid", "This confirmation link is not valid any more.")
    if r["status"] == "unsubscribed":
        return _page("You are unsubscribed", "Ask the workspace owner to add you again if you want these reports.")
    repo.update(r["tenant_id"], "fd_report_recipients", {"id": r["id"]}, {"status": "active", "confirmed_at": repo.now_iso()})
    return _page("Confirmed", f"You will get the {rep.KINDS[r['frequency']].lower()} report. Every email has a link to stop it.")


@router.get("/reports/unsubscribe", response_class=HTMLResponse)
def unsubscribe(token: str):
    r = repo.find_by_token("fd_report_recipients", "unsubscribe_token", token)
    if not r:
        return _page("Link not valid", "This link is not valid any more.")
    repo.update(r["tenant_id"], "fd_report_recipients", {"id": r["id"]},
                {"status": "unsubscribed", "unsubscribed_at": repo.now_iso()})
    return _page("Unsubscribed", "You will not get any more reports or warnings from this workspace.")


# ── HubSpot (read-only) ────────────────────────────────────────────
class HubSpotIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=512)


@router.get("/hubspot")
def hubspot_status(tenant: dict = Depends(ADMIN)):
    c = hs.connection(tenant["id"])
    if not c:
        return {"connected": False}
    runs = repo.find(tenant["id"], "fd_sync_runs", {"source": hs.SOURCE_NAME}, sort=[("started", -1)], limit=1)
    return {"connected": True, "connected_at": c.get("connected_at"), "connected_by": c.get("connected_by"),
            "last_sync_at": c.get("last_sync_at"), "last_error": c.get("last_error"),
            "deals": len(repo.find(tenant["id"], "fd_deals", {"source": hs.SOURCE})),
            "last_run": {k: (runs[0] if runs else {}).get(k) for k in ("mode", "result", "records_read", "deals_saved",
                                                                       "skipped_no_amount", "removed", "finished")}}


@router.post("/hubspot/connect")
async def hubspot_connect(body: HubSpotIn, tenant: dict = Depends(ADMIN), user: dict = Depends(get_current_user)):
    _not_demo(tenant)
    token = body.token.strip()
    try:
        async with hs.Client(token) as c:
            await c.validate()
    except hs.HubSpotError as e:
        raise HTTPException(400, str(e))
    repo.update(tenant["id"], "fd_connections", {"provider": hs.SOURCE},
                {"provider": hs.SOURCE, "token_enc": encrypt(token), "connected_at": repo.now_iso(),
                 "connected_by": user.get("email"), "high_water_ms": None, "last_reread_date": None,
                 "last_error": None}, upsert=True)
    result = await hs.run_sync(tenant["id"], "full")
    return {"connected": True, "sync": result}


@router.post("/hubspot/sync")
async def hubspot_sync(tenant: dict = Depends(ADMIN)):
    if not hs.connection(tenant["id"]):
        raise HTTPException(404, "HubSpot is not connected.")
    return await hs.run_sync(tenant["id"], "incremental")


@router.delete("/hubspot")
def hubspot_disconnect(tenant: dict = Depends(ADMIN)):
    tid = tenant["id"]
    if not repo.delete(tid, "fd_connections", {"provider": hs.SOURCE}):
        raise HTTPException(404, "HubSpot is not connected.")
    removed = repo.delete(tid, "fd_deals", {"source": hs.SOURCE})
    repo.delete(tid, "fd_deal_stage_history", {"source": hs.SOURCE})
    repo.delete(tid, "fd_deal_activities", {"source": hs.SOURCE})
    repo.update_many(tid, "fd_sync_runs", {"source": hs.SOURCE_NAME}, {"result": "undone"})
    return {"ok": True, "deals_removed": removed,
            "note": "HubSpot deals were removed from the dashboard. Nothing was changed in HubSpot."}


# ── schedule ───────────────────────────────────────────────────────
def _report_due(kind: str, local: datetime) -> bool:
    if local.hour < 8:
        return False
    return local.weekday() in (0, 1) if kind == "weekly" else local.day <= 3


def run_tenant(tenant: dict, now: Optional[datetime] = None) -> dict:
    """Warnings + alerts + due reports for one workspace. Safe to run repeatedly."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(ZoneInfo(repo.get_settings(tenant["id"])["timezone"]))
    ctx = svc.Ctx(tenant, today=local.date())
    res = svc.compute(ctx)
    warn.record(ctx, warn.evaluate(ctx, res))
    period = ctx.today.strftime("%Y-%m")
    active = repo.find(ctx.tenant_id, "fd_report_recipients", {"status": "active"})
    out = {"alerts": 0, "reports": 0}
    import email_switch
    if ctx.is_demo or not email_switch.is_enabled():
        return out
    pending = warn.pending_alerts(ctx.tenant_id, period, ctx.view)
    alert_to = [r for r in active if r.get("alerts") and r["audience"] == "founder"]
    if pending and alert_to:
        out["alerts"] = rep.send_alerts(tenant, alert_to, pending)
        warn.mark_alerted(ctx.tenant_id, pending, period, ctx.view)
    for r in active:
        if _report_due(r["frequency"], local) and rep.send_scheduled(tenant, r, r["frequency"], local.date()):
            out["reports"] += 1
    return out


async def founder_ops_loop(tick_seconds: int = 600):
    await asyncio.sleep(60)
    while True:
        try:
            for s in repo.find_all_tenants("fd_settings", {"enabled": True}):
                tenant = db["tenants"].find_one({"id": s["tenant_id"]}, {"_id": 0})
                if not tenant or tenant["id"] == svc.DEMO_TENANT:
                    continue
                conn = hs.connection(tenant["id"])
                mode = hs.due(conn, repo.get_settings(tenant["id"])["timezone"]) if conn else None
                if mode:
                    await hs.run_sync(tenant["id"], mode)
                await asyncio.to_thread(run_tenant, tenant)
        except Exception as e:  # keep the loop alive; each step is idempotent
            print(f"[FounderOps] tick failed: {e!r}")
        await asyncio.sleep(tick_seconds)
