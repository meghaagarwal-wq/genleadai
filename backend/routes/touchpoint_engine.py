"""Touchpoint execution engine — Phase B of the touchpoint feature.

On lead create → instantiate one lead_touchpoint_log row per touchpoint with
status=pending and scheduled_for offset-from-now.

Async background loop (started in server.py) ticks every 60s, picks pending
rows where scheduled_for <= now, generates the message via Claude (using the
touchpoint message_template as INTENT), sends via 360dialog/Meta WhatsApp or
Resend (email), updates status.

Reply-pause: when an inbound message arrives for a lead, all pending rows for
that lead get status=paused. (Reactivation logic deferred.)

Closed-Won / Closed-Lost: stage change → all pending rows for that lead
get status=cancelled.

Owner/admin can override: "Send now" or "Pause Aria for this lead".
"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from deps import db
from routes.tenants import get_active_tenant
from routes.compliance import can_send_email, can_send_outbound
from services import journey_rules

# leads_collection is used by branch handler to tag leads on keyword match
try:
    from deps import leads_collection
except ImportError:
    leads_collection = db["leads"]

log_col = db["lead_touchpoint_log"]
maps_col = db["workspace_touchpoint_maps"]
leads_col = db["leads"]
tenants_col = db["tenants"]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _new_id() -> str:
    return f"ltp_{uuid.uuid4().hex[:12]}"


def _scheduled_for(touchpoint: dict, start: datetime) -> datetime:
    day = float(touchpoint.get("day") or 0)
    hour = int(touchpoint.get("hour") or 0)
    return start + timedelta(days=day, hours=hour)


# ─── Lifecycle hooks ────────────────────────────────────────────────────────
def instantiate_for_lead(tenant_id: str, lead: dict) -> int:
    """On lead create — copy the tenant's active map into per-lead pending rows.

    Returns the number of touchpoints scheduled. Idempotent: skips if rows
    already exist for the lead.
    """
    lead_id = lead.get("id") or str(lead.get("_id"))
    if not lead_id:
        return 0
    existing = log_col.find_one({"tenant_id": tenant_id, "lead_id": lead_id}, {"_id": 1})
    if existing:
        return 0
    tmap = maps_col.find_one({"tenant_id": tenant_id}, {"_id": 0})
    if not tmap or not tmap.get("touchpoints"):
        return 0
    start = _now()
    rows = []
    for tp in tmap["touchpoints"]:
        rows.append({
            "id": _new_id(),
            "tenant_id": tenant_id,
            "lead_id": lead_id,
            "touchpoint_index": tp.get("index", 0),
            "channel": tp.get("channel", "whatsapp"),
            "message_type": tp.get("message_type", "intro"),
            "aria_role": tp.get("aria_role", "autonomous"),
            "message_template": tp.get("message_template", ""),
            "conditions": tp.get("conditions") or {},
            "scheduled_for": _scheduled_for(tp, start).isoformat(),
            "status": "pending",
            "fired_at": None,
            "message_sent": None,
            "retry_count": 0,
            "created_at": _now_iso(),
        })
    if rows:
        log_col.insert_many(rows)
    return len(rows)


def pause_lead(tenant_id: str, lead_id: str) -> int:
    """Pause all pending touchpoints for a lead (called on inbound reply)."""
    r = log_col.update_many(
        {"tenant_id": tenant_id, "lead_id": lead_id, "status": "pending"},
        {"$set": {"status": "paused", "paused_at": _now_iso()}},
    )
    return r.modified_count


def handle_inbound_reply_for_journey(tenant_id: str, lead_id: str, message_body: str) -> Dict[str, Any]:
    """Iter 56 — Wire the 32-touchpoint journey's per-touchpoint conditions to fire
    on real inbound replies.

    Looks at the most recently fired/sent touchpoint for this lead. If it has
    branching conditions, evaluates them and applies the branch:
      - on_negative_keyword match → cancel all pending journey touchpoints
      - on_keyword_match → tag lead + optionally jump to a specific touchpoint
      - on_reply (generic) → notify_user / tag / move / stop
    Tags land on the lead document, notifies create aria_alerts, and jumps
    reshuffle the remaining pending touchpoints to fire from `target_step`.
    """
    body_lower = (message_body or "").lower()

    # Find the most recently 'sent' touchpoint to evaluate against.
    recent = log_col.find_one(
        {"tenant_id": tenant_id, "lead_id": lead_id, "status": "sent"},
        sort=[("fired_at", -1)],
    )
    if not recent:
        return {"evaluated": False, "reason": "no_sent_touchpoint"}
    conditions = recent.get("conditions") or {}
    if not conditions:
        return {"evaluated": False, "reason": "no_conditions"}

    def _matches(kws):
        return any(kw and kw in body_lower for kw in (kws or []))

    def _patch_lead(tag=None):
        if tag:
            leads_collection.update_one(
                {"id": lead_id, "tenant_id": tenant_id},
                {"$addToSet": {"tags": tag}, "$set": {"last_tag_at": _now_iso()}},
            )

    def _stop_journey():
        log_col.update_many(
            {"tenant_id": tenant_id, "lead_id": lead_id, "status": {"$in": ["pending", "paused"]}},
            {"$set": {"status": "cancelled", "cancelled_at": _now_iso(), "cancel_reason": "branch_stop"}},
        )

    def _alert(summary):
        db["aria_alerts"].insert_one({
            "tenant_id": tenant_id, "lead_id": lead_id,
            "kind": "journey_branch_notify",
            "summary": summary[:300],
            "created_at": _now_iso(), "read": False,
        })

    def _move_to(target_step):
        # Cancel remaining pending/paused, then re-instantiate from target onwards
        log_col.update_many(
            {"tenant_id": tenant_id, "lead_id": lead_id, "status": {"$in": ["pending", "paused"]}},
            {"$set": {"status": "cancelled", "cancelled_at": _now_iso(), "cancel_reason": "branch_jump"},
             "$unset": {"paused_at": ""}},
        )
        tmap = maps_col.find_one({"tenant_id": tenant_id})
        if not tmap:
            return
        target_idx = int(target_step) - 1
        if target_idx < 0:
            return
        start = _now()
        new_rows = []
        for tp in tmap.get("touchpoints", []):
            if int(tp.get("index", 0)) < target_idx:
                continue
            new_rows.append({
                "id": _new_id(),
                "tenant_id": tenant_id,
                "lead_id": lead_id,
                "touchpoint_index": tp.get("index", 0),
                "channel": tp.get("channel", "whatsapp"),
                "message_type": tp.get("message_type", "intro"),
                "aria_role": tp.get("aria_role", "autonomous"),
                "message_template": tp.get("message_template", ""),
                "conditions": tp.get("conditions") or {},
                "scheduled_for": _scheduled_for(tp, start).isoformat(),
                "status": "pending",
                "fired_at": None,
                "message_sent": None,
                "retry_count": 0,
                "created_at": _now_iso(),
            })
        if new_rows:
            log_col.insert_many(new_rows)

    # Priority: negative_keyword > keyword_match > on_reply
    neg = conditions.get("on_negative_keyword")
    if neg and _matches(neg.get("keywords")):
        if neg.get("tag"):
            _patch_lead(neg.get("tag"))
        if neg.get("action") == "stop":
            _stop_journey()
        return {"evaluated": True, "branch": "on_negative_keyword", "action": neg.get("action")}

    kw = conditions.get("on_keyword_match")
    if kw and _matches(kw.get("keywords")):
        if kw.get("tag"):
            _patch_lead(kw.get("tag"))
        action = kw.get("action")
        if action == "stop":
            _stop_journey()
        elif action == "notify_user":
            _alert(f"Lead replied with keyword on touchpoint {recent.get('touchpoint_index', 0) + 1}")
        elif action == "move_to_step":
            _move_to(kw.get("target_step", recent.get("touchpoint_index", 0) + 2))
        return {"evaluated": True, "branch": "on_keyword_match", "action": action}

    on_reply = conditions.get("on_reply")
    if on_reply:
        action = on_reply.get("action")
        if on_reply.get("tag"):
            _patch_lead(on_reply.get("tag"))
        if action == "stop":
            _stop_journey()
        elif action == "notify_user":
            _alert(f"Lead replied on touchpoint {recent.get('touchpoint_index', 0) + 1}")
        elif action == "move_to_step":
            _move_to(on_reply.get("target_step", recent.get("touchpoint_index", 0) + 2))
        return {"evaluated": True, "branch": "on_reply", "action": action}

    return {"evaluated": False, "reason": "no_branch_matched"}


def resume_lead(tenant_id: str, lead_id: str) -> int:
    """Resume previously-paused touchpoints (manual operator action)."""
    r = log_col.update_many(
        {"tenant_id": tenant_id, "lead_id": lead_id, "status": "paused"},
        {"$set": {"status": "pending"}, "$unset": {"paused_at": ""}},
    )
    return r.modified_count


def cancel_lead(tenant_id: str, lead_id: str, reason: str = "stage_change") -> int:
    """Cancel all remaining (pending+paused) touchpoints — e.g. Closed Won/Lost."""
    r = log_col.update_many(
        {"tenant_id": tenant_id, "lead_id": lead_id, "status": {"$in": ["pending", "paused"]}},
        {"$set": {"status": "cancelled", "cancel_reason": reason, "cancelled_at": _now_iso()}},
    )
    return r.modified_count


# ─── Send paths ──────────────────────────────────────────────────────────────
async def _render_with_claude(tenant: dict, lead: dict, tp_row: dict) -> Optional[str]:
    try:
        from services.claude_service import claude_call, TaskType
        biz = (tenant.get("settings") or {}).get("business_profile") or {}
        # White-label: prefer the founder-configured business_name from onboarding.
        # Fall back to the workspace name only if onboarding wasn't completed.
        # NEVER let "GenLeadAI" (the platform brand) leak into a tenant's outbound.
        biz_name = (
            (biz.get("business_name") or "").strip()
            or (tenant.get("name") or "").strip()
            or "the team"
        )
        industry = biz.get("industry") or "B2B"
        persona = (tenant.get("settings") or {}).get("aria_persona") or {}
        tone = persona.get("tone") or "friendly_professional"
        aria_name = persona.get("aria_name") or "Aria"
        first_name = (lead.get("name") or "").split()[0] if lead.get("name") else "there"
        product = ((tenant.get("settings") or {}).get("sales_process") or {}).get("product_description") or "our offering"

        # Resolve ICP for this lead (Deliverable 7 — Multi-ICP context injection)
        icp_block = ""
        try:
            from routes.icps import fetch_icp_for_lead
            icp = fetch_icp_for_lead(tenant.get("id"), lead)
            if icp:
                # ICP-specific tone overrides workspace default
                if icp.get("tone"):
                    tone = icp["tone"]
                titles = ", ".join(icp.get("title_targets") or []) or "key decision-makers"
                icp_block = (
                    f"\nLead's ICP profile (use this to tailor the message):\n"
                    f"- Persona: {icp.get('label')}\n"
                    f"- Likely title(s): {titles}\n"
                    f"- Industry: {icp.get('industry') or 'n/a'} · Company size: {icp.get('company_size') or 'n/a'}\n"
                    f"- Pain point: {icp.get('pain_point') or 'n/a'}\n"
                    f"- Value prop to lean into: {icp.get('value_prop') or 'n/a'}\n"
                )
        except Exception as _e:
            print(f"[engine] icp context fetch failed: {_e}")

        system = (
            f"You are {aria_name}, AI sales assistant for {biz_name} (industry: {industry}). "
            f"You ALWAYS represent {biz_name} — never mention 'GenLeadAI', never call yourself a platform, "
            f"never say 'I am an AI from <other company>'. Sign off as {biz_name} only. "
            f"Tone: {tone}. Output ONLY the message body. No preamble, markdown, quotes."
        )
        user_msg = (
            f"Lead first name: {first_name}\nProduct/service: {product}\n"
            f"Channel: {tp_row.get('channel')}\nTouchpoint intent: {tp_row.get('message_type')}"
            f"{icp_block}"
            f"\nBase template (rewrite using lead's name + the product specifics):\n{tp_row.get('message_template')}\n\n"
            "1-3 sentences max, end with one open question."
        )
        chat_text = await claude_call(
            task_type=TaskType.TOUCHPOINT_GENERATION,
            system=system,
            prompt=user_msg,
            tenant_id=tenant.get("id"),
            session_id=f"send-{tp_row['id']}",
        )
        text = (chat_text or "").strip()
        if text.startswith('"') and text.endswith('"'):
            text = text[1:-1]
        return text or None
    except Exception as e:
        print(f"[engine] claude render failed: {e}")
        return None


def _heuristic_render(tenant: dict, lead: dict, tp_row: dict) -> str:
    msg = tp_row.get("message_template", "")
    first_name = (lead.get("name") or "").split()[0] if lead.get("name") else "there"
    persona = (tenant.get("settings") or {}).get("aria_persona") or {}
    aria_name = persona.get("aria_name") or "Aria"
    # White-label: prefer the founder-configured business_name; never default to the platform brand.
    biz_profile = (tenant.get("settings") or {}).get("business_profile") or {}
    biz_name = (
        (biz_profile.get("business_name") or "").strip()
        or (tenant.get("name") or "").strip()
        or "our team"
    )
    product = ((tenant.get("settings") or {}).get("sales_process") or {}).get("product_description") or "our offering"
    return (
        msg.replace("{{first_name}}", first_name)
        .replace("{{aria_name}}", aria_name)
        .replace("{{company}}", biz_name)
        .replace("{{product}}", product[:80])
    )


async def _send_one(row: dict) -> dict:
    """Fire a single due touchpoint. Returns {ok, sent, error?}."""
    tenant_id = row["tenant_id"]
    lead_id = row["lead_id"]

    tenant = tenants_col.find_one({"id": tenant_id}, {"_id": 0})
    lead = leads_col.find_one({"id": lead_id, "tenant_id": tenant_id}, {"_id": 0})
    if not tenant or not lead:
        log_col.update_one({"id": row["id"]}, {"$set": {"status": "failed", "fired_at": _now_iso(), "error": "missing_tenant_or_lead"}})
        return {"ok": False, "error": "missing_tenant_or_lead"}

    # Compliance gate: email follows the campaign rule (B2B needs no opt-in), WhatsApp the consent rule.
    ch = row.get("channel")
    human = ch in ("linkedin_nudge", "linkedin", "call_reminder", "call", "sdr_call")
    if human:
        gate = {"allow": not lead.get("opted_out"), "reason": "opted_out" if lead.get("opted_out") else "ok"}
    else:
        gate = can_send_email(lead) if ch == "email" else can_send_outbound(tenant_id, lead, channel=ch)
    if gate["allow"] and ch == "whatsapp" and journey_rules.whatsapp_strict(tenant_id, row) \
            and not journey_rules.has_whatsapp_consent(lead):
        gate = {"allow": False, "reason": "no_explicit_whatsapp_consent"}
    if not gate["allow"]:
        log_col.update_one({"id": row["id"]}, {"$set": {"status": "skipped", "fired_at": _now_iso(), "skip_reason": gate["reason"]}})
        return {"ok": False, "error": f"skipped:{gate['reason']}"}

    # Human-alert touchpoints: don't send, just notify
    if row.get("aria_role") == "alert_human":
        rendered = f"[ARIA ALERT] Touchpoint #{row['touchpoint_index']+1} for {lead.get('name')}: {row.get('message_template')[:140]}"
        log_col.update_one(
            {"id": row["id"]},
            {"$set": {"status": "alert_sent", "fired_at": _now_iso(), "message_sent": rendered}},
        )
        db["aria_alerts"].insert_one({
            "tenant_id": tenant_id, "lead_id": lead_id, "kind": "touchpoint_alert",
            "summary": rendered, "created_at": _now_iso(), "read": False,
        })
        return {"ok": True, "alert": True}

    # Render copy
    rendered = await _render_with_claude(tenant, lead, row) or _heuristic_render(tenant, lead, row)

    # Founder-dashboard journeys: every email and WhatsApp waits in the approval queue.
    if row.get("origin") == "founder_dashboard" and row.get("channel") in ("email", "whatsapp"):
        ins = db["pending_outreach"].insert_one({
            "tenant_id": tenant_id, "lead_id": lead_id, "channel": row["channel"], "status": "awaiting_owner_approval",
            "subject": f"Following up, {lead.get('name') or ''}".strip(", "), "body": rendered,
            "source": "founder_journey", "touchpoint_log_id": row["id"], "created_at": _now_iso()})
        log_col.update_one({"id": row["id"]}, {"$set": {"status": "awaiting_approval", "fired_at": _now_iso(),
                                                        "approval_id": str(ins.inserted_id), "message_sent": rendered}})
        return {"ok": True, "awaiting_approval": str(ins.inserted_id)}

    channel = row.get("channel", "whatsapp")
    try:
        if channel == "whatsapp":
            from whatsapp_dispatch import send_whatsapp_text
            result = await send_whatsapp_text(lead.get("phone") or "", rendered, tenant_id=tenant_id)
            if not result.get("sent"):
                log_col.update_one(
                    {"id": row["id"]},
                    {"$set": {"status": "failed", "fired_at": _now_iso(), "error": result.get("error"), "message_sent": rendered}},
                    upsert=False,
                )
                return {"ok": False, "error": result.get("error")}
        elif channel == "email":
            email = lead.get("email")
            if not email:
                log_col.update_one({"id": row["id"]}, {"$set": {"status": "skipped", "skip_reason": "no_email", "fired_at": _now_iso()}})
                return {"ok": False, "error": "no_email"}
            await _send_email(tenant, email, lead.get("name") or "there", rendered, row)
        else:
            # LinkedIn + SDR call steps become a task for a person. Never sent automatically.
            task_id = f"ptt_{uuid.uuid4().hex[:12]}"
            kind = "LinkedIn" if "linkedin" in channel else "Call"
            db["pt_tasks"].insert_one({
                "id": task_id, "tenant_id": tenant_id, "lead_id": lead_id, "status": "open", "priority": "normal",
                "title": f"{kind}: {lead.get('name') or 'lead'} (journey step {row.get('touchpoint_index', 0) + 1})",
                "owner": lead.get("owner") or "Unassigned", "due_date": _now_iso()[:10], "channel": channel,
                "suggested_message": rendered, "source_trigger": "journey", "touchpoint_log_id": row["id"],
                "created_at": _now_iso(), "updated_at": _now_iso(),
            })
            log_col.update_one({"id": row["id"]}, {"$set": {"status": "task_created", "fired_at": _now_iso(),
                                                            "task_id": task_id, "message_sent": rendered}})
            return {"ok": True, "task_created": task_id}

        log_col.update_one(
            {"id": row["id"]},
            {"$set": {"status": "sent", "fired_at": _now_iso(), "message_sent": rendered}},
        )
        return {"ok": True}
    except Exception as e:
        log_col.update_one(
            {"id": row["id"]},
            {"$set": {"status": "failed", "fired_at": _now_iso(), "error": str(e), "message_sent": rendered}},
        )
        return {"ok": False, "error": str(e)}


async def _send_email(tenant: dict, to_email: str, name: str, body: str, row: dict) -> None:
    import resend
    if not getattr(resend, "api_key", None):
        resend.api_key = os.getenv("RESEND_API_KEY")
    if not getattr(resend, "api_key", None):
        raise RuntimeError("resend_not_configured")
    subject_match = body.lower().startswith("subject:")
    # White-label — prefer business_profile.business_name (Iter 65). Falls back
    # through tenant name, never to "GenLeadAI".
    biz_name = (
        ((tenant.get("settings") or {}).get("business_profile") or {}).get("business_name")
        or tenant.get("name") or "the team"
    )
    subject = f"A quick note from {biz_name}"
    if subject_match:
        first_line, _, rest = body.partition("\n")
        subject = first_line.replace("Subject:", "", 1).strip() or subject
        body = rest.strip() or body

    # Route through the safe wrapper so Resend test-mode (no verified domain)
    # forwards to the admin inbox instead of silently 403-ing per-recipient.
    # The wrapper also logs every send to `email_delivery_log` for ops.
    try:
        from email_delivery import send_email_safe
        # Convert the plain-text body to a minimal HTML body the wrapper expects.
        html_body = "<div style='font-family: -apple-system, sans-serif; max-width: 600px;'>" + \
                    body.replace("\n", "<br>") + "</div>"
        result = await asyncio.to_thread(
            send_email_safe,
            to_email=to_email,
            subject=subject,
            html=html_body,
            purpose="touchpoint",
        )
        if not result.delivered:
            raise RuntimeError(result.detail or "email_not_delivered")
    except ImportError:
        # Fallback to direct send if wrapper isn't available (legacy path).
        await asyncio.to_thread(resend.Emails.send, {
            "from": os.getenv("SENDER_EMAIL", "onboarding@resend.dev"),
            "to": [to_email],
            "subject": subject,
            "text": body,
        })


# ─── Background loop ────────────────────────────────────────────────────────
async def engine_tick() -> dict:
    """Pick due touchpoints and fire them. Capped at 30 per tick to avoid stampede."""
    import email_switch
    now_iso = _now_iso()
    q = {"status": "pending", "scheduled_for": {"$lte": now_iso}}
    if not email_switch.is_enabled():  # email steps wait until the admin turns email back on
        q["channel"] = {"$ne": "email"}
    cursor = log_col.find(
        q,
        {"_id": 0},
    ).limit(30)
    rows = list(cursor)
    sent = 0
    failed = 0
    for row in rows:
        result = await _send_one(row)
        if result.get("ok"):
            sent += 1
        else:
            failed += 1
    return {"checked": len(rows), "sent": sent, "failed": failed}


async def engine_loop():
    """Run forever — tick every 60s. Called from server.py startup."""
    print("[touchpoint-engine] started (60s tick)")
    while True:
        try:
            stats = await engine_tick()
            if stats["checked"]:
                print(f"[touchpoint-engine] tick → {stats}")
        except Exception as e:
            print(f"[touchpoint-engine] tick error: {e}")
        await asyncio.sleep(60)


# ─── HTTP API ────────────────────────────────────────────────────────────────
router = APIRouter(prefix="/api/touchpoints", tags=["touchpoint-engine"])


@router.get("/lead/{lead_id}/journey")
async def get_journey(lead_id: str, tenant: dict = Depends(get_active_tenant)):
    """Return the full touchpoint journey for one lead."""
    rows = list(log_col.find(
        {"tenant_id": tenant["id"], "lead_id": lead_id},
        {"_id": 0},
    ).sort("touchpoint_index", 1))
    return {"lead_id": lead_id, "touchpoints": rows}


class JourneyAction(BaseModel):
    action: str  # send_now | pause_lead | resume_lead | cancel_remaining


@router.post("/lead/{lead_id}/action")
async def journey_action(lead_id: str, payload: JourneyAction, tenant: dict = Depends(get_active_tenant)):
    if tenant.get("_member_role") not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Not allowed")
    if payload.action == "pause_lead":
        n = pause_lead(tenant["id"], lead_id)
        return {"status": "ok", "paused": n}
    if payload.action == "resume_lead":
        n = resume_lead(tenant["id"], lead_id)
        return {"status": "ok", "resumed": n}
    if payload.action == "cancel_remaining":
        n = cancel_lead(tenant["id"], lead_id, reason="manual_cancel")
        return {"status": "ok", "cancelled": n}
    raise HTTPException(status_code=400, detail="Unknown action")


@router.post("/touchpoint/{tp_id}/send-now")
async def send_now(tp_id: str, tenant: dict = Depends(get_active_tenant)):
    """Owner override: fire a specific pending touchpoint immediately."""
    if tenant.get("_member_role") not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Owner/Admin only")
    row = log_col.find_one({"id": tp_id, "tenant_id": tenant["id"]}, {"_id": 0})
    if not row:
        raise HTTPException(status_code=404, detail="Touchpoint not found")
    if row.get("status") not in ("pending", "paused", "failed"):
        raise HTTPException(status_code=409, detail=f"Cannot send touchpoint in status '{row.get('status')}'")
    result = await _send_one(row)
    return {"status": "fired", "result": result}


# Instantiation endpoint — used by lead-create paths that don't auto-hook.
class InstantiatePayload(BaseModel):
    lead_id: str


@router.post("/lead/instantiate")
async def http_instantiate(payload: InstantiatePayload, tenant: dict = Depends(get_active_tenant)):
    if tenant.get("_member_role") not in ("owner", "admin", "member"):
        raise HTTPException(status_code=403, detail="Not allowed")
    lead = leads_col.find_one({"id": payload.lead_id, "tenant_id": tenant["id"]}, {"_id": 0})
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    n = instantiate_for_lead(tenant["id"], lead)
    return {"status": "ok", "scheduled": n}


@router.get("/whatsapp-consent-preview")
async def whatsapp_consent_preview(current_user: dict = Depends(__import__("deps").get_current_user)):
    """Master admin: how many leads would stop if explicit WhatsApp consent were enforced, by workspace."""
    if current_user.get("role") != "master_admin":
        raise HTTPException(403, "Master admin only.")
    return {"workspaces": journey_rules.whatsapp_consent_preview(), "enforced": False}
