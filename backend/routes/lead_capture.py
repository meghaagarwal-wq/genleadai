"""Lead capture — public endpoint + embeddable widget configuration.

Workflow:
  1. Tenant configures widget look + fields in Settings → Lead Capture.
  2. They copy the embed snippet (loads `/aria-widget.js`) onto their site.
  3. Visitors submit the form → `POST /api/leads/capture` (no auth, tenant_id in body).
  4. Endpoint creates a lead, fires CRM sync, auto-instantiates touchpoints,
     respects opt-in compliance.
"""
from __future__ import annotations
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, EmailStr

from deps import db, get_current_user
from routes.tenants import get_active_tenant, require_tenant_role
from services.lead_channels import normalize_channel

router = APIRouter(prefix="/api/lead-capture", tags=["lead-capture"])
public_router = APIRouter(prefix="/api/leads", tags=["lead-capture-public"])
widget_public_router = APIRouter(prefix="/api/lead-capture", tags=["lead-capture-public"])

tenants_col = db["tenants"]
leads_col = db["leads"]
widget_col = db["lead_capture_widgets"]


# ─── Tenant-side: widget configuration ──────────────────────────────────────
class WidgetConfig(BaseModel):
    enabled: bool = True
    mode: str = Field("popup", pattern="^(inline|popup|floating)$")
    title: str = "Get in touch"
    subtitle: str = "Tell us about your needs — Aria replies within minutes."
    button_label: str = "Send message"
    accent_color: str = "#7C35DC"
    fields: List[str] = Field(default_factory=lambda: ["first_name", "email", "phone", "message"])
    require_consent: bool = True
    consent_text: str = "I agree to be contacted via WhatsApp/email regarding my enquiry."
    allowed_origins: List[str] = Field(default_factory=list)  # CORS allowlist; empty = any
    # Click-to-WhatsApp lite widget (separate floating button, optional add-on).
    wa_enabled: bool = False
    wa_phone: str = ""          # E.164 format e.g. +919999999999
    wa_text: str = "Hi! I saw your website and would like to know more."
    wa_label: str = "Chat on WhatsApp"
    wa_color: str = "#25D366"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/config")
async def get_config(tenant: dict = Depends(get_active_tenant)):
    doc = widget_col.find_one({"tenant_id": tenant["id"]}, {"_id": 0})
    if not doc:
        doc = {**WidgetConfig().model_dump(), "tenant_id": tenant["id"]}
    backend_url = os.environ.get("BACKEND_URL", "").rstrip("/")
    return {
        "config": doc,
        "embed_snippet": _build_snippet(tenant["id"], backend_url),
        "wa_embed_snippet": _build_wa_snippet(doc, tenant["id"], backend_url),
        "widget_js_url": f"{backend_url}/aria-widget.js" if backend_url else "/aria-widget.js",
    }


@router.post("/config")
async def save_config(payload: WidgetConfig, tenant: dict = Depends(get_active_tenant), current_user: dict = Depends(get_current_user)):
    if tenant.get("_member_role") not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Owner/Admin only")
    doc = {**payload.model_dump(), "tenant_id": tenant["id"], "updated_at": _now()}
    widget_col.update_one({"tenant_id": tenant["id"]}, {"$set": doc}, upsert=True)
    return {"status": "ok", "config": doc}


def _build_snippet(tenant_id: str, backend_url: str) -> str:
    base = backend_url or "https://your-aria-backend.example.com"
    return (
        f'<!-- Aria Lead Capture Widget -->\n'
        f'<script>\n'
        f'  window.AriaWidget = window.AriaWidget || {{}};\n'
        f'  window.AriaWidget.tenantId = "{tenant_id}";\n'
        f'  window.AriaWidget.endpoint = "{base}";\n'
        f'</script>\n'
        f'<script src="{base}/aria-widget.js" async defer></script>'
    )


def _build_wa_snippet(cfg: dict, tenant_id: str, backend_url: str) -> str:
    """Embed snippet for the Click-to-WhatsApp floating button (aria-wa-widget.js).
    Always returns the snippet — UI decides whether to display based on wa_enabled.
    """
    base = backend_url or "https://your-aria-backend.example.com"
    phone = (cfg.get("wa_phone") or "+919999999999").strip()
    text = (cfg.get("wa_text") or "Hi! I saw your website and would like to know more.").replace('"', '\\"')
    label = (cfg.get("wa_label") or "Chat on WhatsApp").replace('"', '\\"')
    color = cfg.get("wa_color") or "#25D366"
    return (
        f'<!-- Aria Click-to-WhatsApp Widget -->\n'
        f'<script>\n'
        f'  window.AriaWaWidget = {{\n'
        f'    phone: "{phone}",\n'
        f'    text: "{text}",\n'
        f'    tenantId: "{tenant_id}",\n'
        f'    endpoint: "{base}",\n'
        f'    label: "{label}",\n'
        f'    color: "{color}"\n'
        f'  }};\n'
        f'</script>\n'
        f'<script src="{base}/aria-wa-widget.js" async defer></script>'
    )


# ─── Public-side: lead capture ───────────────────────────────────────────────
PHONE_RE = re.compile(r"[^\d+]")


class CapturePayload(BaseModel):
    tenant_id: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    message: Optional[str] = None
    consent: bool = False
    utm_source: Optional[str] = None
    utm_campaign: Optional[str] = None
    utm_medium: Optional[str] = None
    source_detail: Optional[str] = "website_widget"
    utm_content: Optional[str] = None
    utm_term: Optional[str] = None
    gclid: Optional[str] = None
    fbclid: Optional[str] = None
    landing_page: Optional[str] = None
    referrer: Optional[str] = None
    website: Optional[str] = None
    channels_used: Optional[str] = None
    consent_whatsapp: bool = False
    consent_email: bool = False
    consent_text: Optional[str] = None
    hp: Optional[str] = None  # honeypot


@public_router.post("/capture")
async def capture_lead(payload: CapturePayload, request: Request):
    """Public endpoint — accepts a lead from the embeddable widget."""
    tenant = tenants_col.find_one({"id": payload.tenant_id}, {"_id": 0, "id": 1, "name": 1, "settings": 1})
    if not tenant:
        raise HTTPException(status_code=404, detail="Workspace not found")

    if payload.hp:
        # Honeypot filled in: bot. Return a normal-looking OK, create nothing.
        return {"status": "ok", "lead_id": None, "deduplicated": False}

    cfg = widget_col.find_one({"tenant_id": payload.tenant_id}, {"_id": 0}) or {}
    if cfg.get("enabled") is False:
        raise HTTPException(status_code=403, detail="Lead capture is disabled for this workspace")
    _any_consent = bool(payload.consent or payload.consent_whatsapp or payload.consent_email)
    _internal = bool(getattr(request.state, "internal_capture", False))
    if cfg.get("require_consent", True) and not _any_consent and not _internal:
        raise HTTPException(status_code=400, detail="Consent required")

    # Origin allowlist (best-effort; if origin missing we allow)
    origin = request.headers.get("origin") or ""
    allowed = cfg.get("allowed_origins") or []
    if allowed and origin and not any(origin.startswith(o.strip().rstrip("/")) for o in allowed):
        raise HTTPException(status_code=403, detail=f"Origin {origin} not allowed for this widget")

    # Per-channel consent. Legacy "consent" alone = both channels.
    _legacy = bool(payload.consent and not payload.consent_whatsapp and not payload.consent_email)
    _c_wa = bool(payload.consent_whatsapp or _legacy)
    _c_em = bool(payload.consent_email or _legacy)
    _consent_doc = {
        "whatsapp": _c_wa,
        "email": _c_em,
        "text": payload.consent_text,
        "at": _now(),
        "source": (payload.source_detail or "webhook") if _internal else "website_form",
        "landing_page": payload.landing_page,
        "ip": (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() or None,
    }
    # De-dupe by phone (last 10 digits) or email
    phone_clean = PHONE_RE.sub("", payload.phone or "")
    phone_tail = phone_clean[-10:] if phone_clean else None
    existing = None
    if phone_tail:
        existing = leads_col.find_one({"tenant_id": payload.tenant_id, "phone": {"$regex": f"{re.escape(phone_tail)}$"}}, {"_id": 0})
    if not existing and payload.email:
        existing = leads_col.find_one({"tenant_id": payload.tenant_id, "email": str(payload.email)}, {"_id": 0})

    # Ad tags and click IDs for this visit (first one kept; repeats appended).
    attribution = {k: v for k, v in {
        "utm_source": payload.utm_source,
        "utm_medium": payload.utm_medium,
        "utm_campaign": payload.utm_campaign,
        "utm_content": payload.utm_content,
        "utm_term": payload.utm_term,
        "gclid": payload.gclid,
        "fbclid": payload.fbclid,
        "landing_page": payload.landing_page,
        "referrer": payload.referrer,
    }.items() if v}
    _has_tags = bool(attribution)
    _norm = normalize_channel(payload.utm_source, payload.utm_medium, payload.gclid, payload.fbclid, payload.referrer)
    attribution["captured_at"] = _now()
    attribution["channel"] = _norm["channel"]
    attribution["paid"] = _norm["paid"]

    def _dup_consent_set(ex):
        """Current consent flags on a repeat submission: channels can only be added."""
        ex = ex or {}
        wa = bool(ex.get("consent_whatsapp")) or _c_wa
        em = bool(ex.get("consent_email")) or _c_em
        out = {"opted_in": True, "consent_whatsapp": wa, "consent_email": em, "consent_status": "given"}
        if not ex.get("opted_in_at"):
            out["opted_in_at"] = _now()
        if not ex.get("consent"):
            out["consent"] = _consent_doc  # first record only; never overwritten
        if ex.get("opted_in_source") != "replied_first":
            out["opted_in_source"] = "website_form"
        return out

    if existing:
        # Update existing lead — append source_history, bump score by +5, do NOT reset touchpoints
        push = {"source_history": {"source": "website_widget", "at": _now(), "utm": {
            "source": payload.utm_source, "campaign": payload.utm_campaign, "medium": payload.utm_medium,
        }}}
        backfill = []
        if _any_consent:
            if existing.get("consent") and not existing.get("consent_history"):
                backfill.append(existing["consent"])  # pre-history lead: keep its original record
            push["consent_history"] = {"$each": backfill + [_consent_doc]}
        if _has_tags:
            push["attribution_history"] = attribution
        leads_col.update_one(
            {"id": existing["id"]},
            {
                "$push": push,
                "$inc": {"icp_score": 5},
                "$set": {"updated_at": _now(), "last_activity_at": _now(),
                         **(_dup_consent_set(existing) if _any_consent else {})},
            },
        )
        return {"status": "ok", "lead_id": existing["id"], "deduplicated": True}

    _channel = _norm["channel"] if _norm["channel"] != "unknown" else "website_widget"
    _first = (payload.first_name or "").strip() or "Lead"
    _full_name = f"{_first} {(payload.last_name or '').strip()}".strip()
    _held = (not _any_consent) and _internal

    # Create new lead
    lead_id = str(uuid.uuid4())
    lead_doc = {
        "id": lead_id,
        "tenant_id": payload.tenant_id,
        "first_name": (payload.first_name or "").strip() or "Lead",
        "last_name": (payload.last_name or "").strip(),
        "email": str(payload.email) if payload.email else None,
        "phone": phone_clean or None,
        "company_name": (payload.company or "").strip(),
        "notes": (payload.message or "").strip(),
        "status": "new",
        "icp_score": 50,
        "icp_tier": "warm",
        "lead_type": "B2C",
        "source_channel": _channel,
        "name": _full_name,
        "attribution": attribution,
        "attribution_history": [attribution],
        "channel": _norm,
        "website": (payload.website or "").strip() or None,
        "channels_used": payload.channels_used,
        "source_type": "website_widget",
        "source_detail": payload.source_detail or "website_widget",
        "utm_source": payload.utm_source,
        "utm_campaign": payload.utm_campaign,
        "utm_medium": payload.utm_medium,
        "source_history": [{"source": "website_widget", "at": _now()}],
        "opted_in": _any_consent,
        "opted_in_at": _now() if _any_consent else None,
        "opted_in_source": "website_form" if _any_consent else None,
        "consent": _consent_doc if _any_consent else None,
        "consent_history": [_consent_doc] if _any_consent else [],
        "consent_status": "given" if _any_consent else ("held_missing_consent" if _held else "none"),
        "consent_whatsapp": _c_wa,
        "consent_email": _c_em,
        "needs_review": False,
        "stale": False,
        "high_intent": False,
        "created_at": _now(),
        "updated_at": _now(),
        "last_activity_at": _now(),
    }
    leads_col.insert_one(lead_doc)

    # Fire downstream side-effects (best-effort, swallowed errors so the
    # external caller always gets a 200 even if internals hiccup)
    try:
        from routes.touchpoint_engine import instantiate_for_lead
        instantiate_for_lead(payload.tenant_id, lead_doc)
    except Exception:
        pass
    try:
        from routes.crm_sync import fire_event as crm_fire_event
        crm_fire_event(payload.tenant_id, lead_doc, "lead.created", {"source": "website_widget"})
    except Exception:
        pass

    return {"status": "ok", "lead_id": lead_id, "deduplicated": False}



@router.get("/consent-held")
async def consent_held(tenant: dict = Depends(require_tenant_role(["owner", "admin"]))):
    """Leads captured by webhook without explicit consent, by source. ARIA will not message them."""
    rows = list(leads_col.aggregate([
        {"$match": {"tenant_id": tenant["id"], "consent_status": "held_missing_consent", "opted_in": {"$ne": True}}},
        {"$group": {"_id": {"$ifNull": ["$source_detail", "unknown"]}, "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]))
    by_source = [{"source": r["_id"], "count": r["count"]} for r in rows]
    return {"total": sum(r["count"] for r in by_source), "by_source": by_source}


# ─── Public widget config (no auth — for embedded JS) ───────────────────────
@widget_public_router.get("/public-config")
async def public_config(tenant_id: str):
    """Public-readable subset of the widget config — never returns secrets."""
    cfg = widget_col.find_one({"tenant_id": tenant_id}, {"_id": 0, "tenant_id": 0, "updated_at": 0, "allowed_origins": 0})
    if not cfg:
        cfg = WidgetConfig().model_dump()
        cfg.pop("allowed_origins", None)
    return {"config": cfg}
