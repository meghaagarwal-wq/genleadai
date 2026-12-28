"""Journey rules shared by the touchpoint engine and the inbound reply path (1A-2).

- A reply pauses the journey for the person and everyone at their company.
- Out-of-office replies are ignored.
- A "no" or unsubscribe stops that person on every channel; colleagues stay
  paused until someone reviews them.
- WhatsApp needs explicit consent (strict mode per workspace, always for
  founder-dashboard journeys). An opt-out always wins.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from deps import db

FREE_MAIL = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com", "live.com",
             "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "rediffmail.com", "zoho.com",
             "yandex.com", "gmx.com", "mail.com", "msn.com"}
_OOO = re.compile(r"\b(out of (the )?office|automatic reply|auto[- ]?reply|autoreply|on (annual |paternity |maternity )?leave"
                  r"|away (from the office )?until|currently away|limited access to (my )?email|ooo)\b", re.I)
_NO = re.compile(r"\b(not interested|no thanks|no thank you|unsubscribe|stop|remove me|do not contact|don't contact"
                 r"|please don't email|take me off)\b", re.I)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def is_out_of_office(text: str) -> bool:
    return bool(_OOO.search(text or ""))


def is_no(text: str, intent: Optional[str] = None) -> bool:
    return intent in ("not_interested", "unsubscribe") or bool(_NO.search(text or ""))


def business_domain(email: Optional[str]) -> Optional[str]:
    e = (email or "").strip().lower()
    if "@" not in e:
        return None
    d = e.split("@", 1)[1]
    reserved = d in ("example.com", "example.org", "example.net", "localhost") or \
        d.endswith((".example", ".test", ".invalid", ".localhost"))
    return None if d in FREE_MAIL or reserved else d


def _norm_company(c: Optional[str]) -> Optional[str]:
    c = re.sub(r"[^a-z0-9]+", " ", (c or "").lower()).strip()
    c = re.sub(r"\b(pvt|private|ltd|limited|inc|llc|llp|co|corp|the)\b", "", c).strip()
    return c or None


def colleagues(tenant_id: str, lead: dict) -> list:
    """Other leads at the same company: CRM company name, else business email domain. Never free-mail domains."""
    comp = _norm_company(lead.get("company") or lead.get("company_name"))
    dom = business_domain(lead.get("email"))
    out = []
    if not comp and not dom:
        return out
    for other in db["leads"].find({"tenant_id": tenant_id, "id": {"$ne": lead.get("id")}},
                                  {"_id": 0, "id": 1, "company": 1, "company_name": 1, "email": 1}):
        if (comp and _norm_company(other.get("company") or other.get("company_name")) == comp) or \
                (dom and business_domain(other.get("email")) == dom):
            out.append(other["id"])
    return out


def _journey_lead(tenant_id: str, lead: dict) -> Optional[dict]:
    """Inbound replies arrive with a pt_leads doc; the journey runs on `leads`. Match by id, then email."""
    found = db["leads"].find_one({"tenant_id": tenant_id, "id": lead.get("id")}, {"_id": 0})
    if not found and lead.get("email"):
        found = db["leads"].find_one({"tenant_id": tenant_id, "email": {"$regex": f"^{re.escape(lead['email'])}$",
                                                                        "$options": "i"}}, {"_id": 0})
    return found


def pause(tenant_id: str, lead_ids: list, reason: str, needs_review: bool = False) -> int:
    if not lead_ids:
        return 0
    r = db["lead_touchpoint_log"].update_many(
        {"tenant_id": tenant_id, "lead_id": {"$in": lead_ids}, "status": "pending"},
        {"$set": {"status": "paused", "paused_at": _now(), "pause_reason": reason, "needs_review": needs_review}})
    return r.modified_count


def stop_all_channels(tenant_id: str, lead: dict, reason: str) -> dict:
    """Opt the person out and cancel every remaining step on every channel."""
    lid = lead["id"]
    db["leads"].update_one({"tenant_id": tenant_id, "id": lid},
                           {"$set": {"opted_out": True, "opted_out_at": _now(), "opt_out_reason": reason}})
    db["pt_leads"].update_one({"tenant_id": tenant_id, "id": lid},
                              {"$set": {"opted_out": True, "opted_out_at": _now(), "opt_out_reason": reason}})
    steps = db["lead_touchpoint_log"].update_many(
        {"tenant_id": tenant_id, "lead_id": lid, "status": {"$in": ["pending", "paused"]}},
        {"$set": {"status": "cancelled", "cancelled_at": _now(), "cancel_reason": reason}}).modified_count
    camps = db["contact_campaign_status"].update_many(
        {"tenant_id": tenant_id, "contact_id": lid, "status": {"$in": ["active", "paused", "held_email_backlog"]}},
        {"$set": {"status": "stopped", "stopped_reason": reason, "stopped_at": _now()}}).modified_count
    if lead.get("phone"):
        from routes.compliance import opt_out_phone
        opt_out_phone(tenant_id, lead["phone"], reason=reason)
    return {"journey_steps_cancelled": steps, "campaigns_stopped": camps}


def on_reply(tenant_id: str, lead: dict, text: str, intent: Optional[str] = None) -> dict:
    if is_out_of_office(text):
        return {"action": "ignored_out_of_office"}
    person = _journey_lead(tenant_id, lead) or lead
    team = colleagues(tenant_id, person)
    if is_no(text, intent):
        out = stop_all_channels(tenant_id, person, "said_no")
        return {"action": "stopped", **out, "colleagues_paused": pause(tenant_id, team, "colleague_said_no", True)}
    return {"action": "paused", "paused": pause(tenant_id, [person["id"]], "replied"),
            "colleagues_paused": pause(tenant_id, team, "colleague_replied")}


def has_whatsapp_consent(lead: dict) -> bool:
    if lead.get("opted_out"):
        return False
    if lead.get("consent_whatsapp") is True or lead.get("opted_in_source") == "replied_first":
        return True
    return any(h.get("whatsapp") is True for h in (lead.get("consent_history") or []))


def whatsapp_strict(tenant_id: str, row: Optional[dict] = None) -> bool:
    if row and row.get("origin") == "founder_dashboard":
        return True
    t = db["tenants"].find_one({"id": tenant_id}, {"_id": 0, "settings.whatsapp_consent_strict": 1}) or {}
    return bool((t.get("settings") or {}).get("whatsapp_consent_strict"))


def whatsapp_consent_preview() -> list:
    """Leads with WhatsApp journey steps still to send that would stop under the strict rule, by workspace."""
    by: dict = {}
    pending = db["lead_touchpoint_log"].aggregate([
        {"$match": {"channel": "whatsapp", "status": {"$in": ["pending", "paused"]}}},
        {"$group": {"_id": {"t": "$tenant_id", "l": "$lead_id"}}}])
    for p in pending:
        t, lid = p["_id"]["t"], p["_id"]["l"]
        lead = db["leads"].find_one({"tenant_id": t, "id": lid}, {"_id": 0}) or {}
        b = by.setdefault(t, {"tenant_id": t, "leads_with_whatsapp_steps": 0, "would_stop": 0})
        b["leads_with_whatsapp_steps"] += 1
        if not has_whatsapp_consent(lead):
            b["would_stop"] += 1
    for t, b in by.items():
        b["name"] = (db["tenants"].find_one({"id": t}, {"_id": 0, "name": 1}) or {}).get("name")
        b["strict_on"] = whatsapp_strict(t)
    return sorted(by.values(), key=lambda b: -b["would_stop"])
