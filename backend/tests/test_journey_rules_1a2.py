"""1A-2 journey engine fixes: reply pause (person + company), OOO ignored, 'no' stops every channel,
LinkedIn/call create tasks, explicit WhatsApp consent (strict), B2B email gate."""
import asyncio
import uuid

import pytest

from deps import db
from routes import touchpoint_engine as eng
from services import journey_rules as jr

T = f"ten_jr_{uuid.uuid4().hex[:6]}"


@pytest.fixture(autouse=True, scope="module")
def _tenant():
    db["tenants"].insert_one({"id": T, "name": "Journey test", "mode": "b2b", "settings": {}})
    yield
    for c in ("tenants", "leads", "pt_leads", "lead_touchpoint_log", "pt_tasks", "contact_campaign_status",
              "compliance_optouts", "aria_alerts"):
        db[c].delete_many({"$or": [{"id": T}, {"tenant_id": T}]})


def _lead(**kw):
    lid = f"l_{uuid.uuid4().hex[:8]}"
    db["leads"].insert_one({"id": lid, "tenant_id": T, "name": "Asha", **kw})
    return lid


def _step(lid, channel="email", status="pending", **kw):
    sid = f"s_{uuid.uuid4().hex[:8]}"
    db["lead_touchpoint_log"].insert_one({"id": sid, "tenant_id": T, "lead_id": lid, "channel": channel, "status": status,
                                          "touchpoint_index": 0, "message_template": "Hi {first_name}", **kw})
    return sid


def _status(sid):
    return db["lead_touchpoint_log"].find_one({"id": sid})["status"]


def test_reply_pauses_person_and_company_by_domain_and_crm_company():
    a = _lead(email="ravi@kestrel-logistics.in", company="Kestrel Logistics")
    b = _lead(email="mira@kestrel-logistics.in")                       # same business domain
    c = _lead(email="sam@gmail.com", company="Kestrel Logistics Pvt Ltd")  # same CRM company
    d = _lead(email="other@gmail.com")                             # free mail, other company: untouched
    steps = {x: _step(x) for x in (a, b, c, d)}
    out = jr.on_reply(T, {"id": a, "email": "ravi@kestrel-logistics.in"}, "Thanks, can we talk Tuesday?")
    assert out["action"] == "paused" and out["colleagues_paused"] == 2
    assert [_status(steps[x]) for x in (a, b, c, d)] == ["paused", "paused", "paused", "pending"]


def test_free_mail_domain_never_groups_people():
    a = _lead(email="one@gmail.com")
    b = _lead(email="two@gmail.com")
    sb = _step(b)
    jr.on_reply(T, {"id": a, "email": "one@gmail.com"}, "Sounds good")
    assert _status(sb) == "pending"


def test_out_of_office_is_ignored():
    a = _lead(email="x@ooo.example")
    sa = _step(a)
    assert jr.on_reply(T, {"id": a}, "Automatic reply: I am out of the office until 3 Jan")["action"] == "ignored_out_of_office"
    assert _status(sa) == "pending"


def test_no_stops_every_channel_and_colleagues_need_review():
    a = _lead(email="no@halden-retail.in", phone="+91 98765 11111")
    b = _lead(email="ok@halden-retail.in")
    sa_e, sa_w, sa_p = _step(a, "email"), _step(a, "whatsapp"), _step(a, "linkedin_nudge", status="paused")
    sb = _step(b)
    db["contact_campaign_status"].insert_one({"id": f"c_{a}", "tenant_id": T, "contact_id": a, "status": "active"})
    out = jr.on_reply(T, {"id": a}, "Not interested, please remove me", intent="not_interested")
    assert out["action"] == "stopped" and out["journey_steps_cancelled"] == 3 and out["campaigns_stopped"] == 1
    assert [_status(s) for s in (sa_e, sa_w, sa_p)] == ["cancelled"] * 3
    assert db["leads"].find_one({"id": a})["opted_out"] is True
    row = db["lead_touchpoint_log"].find_one({"id": sb})
    assert row["status"] == "paused" and row["needs_review"] is True and row["pause_reason"] == "colleague_said_no"
    assert db["leads"].find_one({"id": b}).get("opted_out") is None


@pytest.mark.parametrize("channel", ["linkedin_nudge", "call_reminder"])
def test_linkedin_and_call_create_task_never_sent(channel, monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("must not send")
    monkeypatch.setattr(eng, "_send_email", boom)
    lid = _lead(email="t@task.example", opted_in=True)
    sid = _step(lid, channel)
    res = asyncio.run(eng._send_one(db["lead_touchpoint_log"].find_one({"id": sid}, {"_id": 0})))
    task = db["pt_tasks"].find_one({"id": res["task_created"]})
    assert _status(sid) == "task_created" and task["status"] == "open" and task["lead_id"] == lid


def test_b2b_email_needs_no_opt_in_but_respects_opt_out(monkeypatch):
    sent = []

    async def fake(tenant, to, name, body, row):
        sent.append(to)
    monkeypatch.setattr(eng, "_send_email", fake)
    a, b = _lead(email="b2b@cold.example"), _lead(email="out@cold.example", opted_out=True)
    sa, sb = _step(a), _step(b)
    asyncio.run(eng._send_one(db["lead_touchpoint_log"].find_one({"id": sa}, {"_id": 0})))
    asyncio.run(eng._send_one(db["lead_touchpoint_log"].find_one({"id": sb}, {"_id": 0})))
    assert sent == ["b2b@cold.example"] and _status(sa) == "sent" and _status(sb) == "skipped"


@pytest.mark.parametrize("lead,ok", [
    ({"consent_whatsapp": True}, True),
    ({"opted_in_source": "replied_first"}, True),
    ({"consent_history": [{"whatsapp": True, "email": False}]}, True),
    ({}, False),
    ({"consent_whatsapp": False}, False),
    ({"consent_whatsapp": True, "opted_out": True}, False),
])
def test_explicit_whatsapp_consent(lead, ok):
    assert jr.has_whatsapp_consent(lead) is ok


def test_whatsapp_strict_only_for_founder_journeys_until_enabled(monkeypatch):
    async def fake_wa(phone, text, tenant_id=None):
        return {"sent": True}
    import whatsapp_dispatch
    monkeypatch.setattr(whatsapp_dispatch, "send_whatsapp_text", fake_wa)
    old = _lead(phone="+91 90000 12345", opted_in=True)          # older lead, no consent flag
    s_old, s_fd = _step(old, "whatsapp"), _step(old, "whatsapp", origin="founder_dashboard")
    asyncio.run(eng._send_one(db["lead_touchpoint_log"].find_one({"id": s_old}, {"_id": 0})))
    asyncio.run(eng._send_one(db["lead_touchpoint_log"].find_one({"id": s_fd}, {"_id": 0})))
    assert _status(s_old) == "sent"                                # existing journeys unchanged until you say yes
    row = db["lead_touchpoint_log"].find_one({"id": s_fd})
    assert row["status"] == "skipped" and row["skip_reason"] == "no_explicit_whatsapp_consent"
    pv = {w["tenant_id"]: w for w in jr.whatsapp_consent_preview()}
    assert pv.get(T) is None or pv[T]["strict_on"] is False


# ── Journey tab API ─────────────────────────────────────────────────
def _client(tenant, role="owner"):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from deps import get_current_user
    from routes import founder
    from routes.tenants import get_active_tenant
    app = FastAPI()
    app.include_router(founder.router)
    app.dependency_overrides[get_active_tenant] = lambda: {**tenant, "_member_role": role}
    app.dependency_overrides[get_current_user] = lambda: {"email": "o@x.example"}
    return TestClient(app)


def test_board_move_never_touches_crm_deal_stage():
    lid = _lead(email="cfo@moveco.example", company="MoveCo")
    _step(lid)
    db["fd_deals"].insert_one({"tenant_id": T, "source": "hubspot", "source_id": "hs1", "name": "MoveCo", "company": "MoveCo",
                               "stage": "Proposal", "status": "open", "value_minor": 500000, "currency": "INR", "is_demo": False})
    db["crm_integrations"].insert_one({"tenant_id": T, "provider": "hubspot", "marker": "untouched"})
    c = _client({"id": T, "mode": "b2b", "currency": "INR"})
    acct = next(a for a in c.get("/api/founder/journey").json()["accounts"] if a["name"] == "MoveCo")
    assert acct["deal_value"]["minor"] == 500000
    r = c.post("/api/founder/journey/stage", json={"key": acct["key"], "stage": "Meeting booked"})
    assert r.json() == {"ok": True, "crm_changed": False}
    assert db["fd_deals"].find_one({"tenant_id": T, "source_id": "hs1"})["stage"] == "Proposal"
    assert next(a for a in c.get("/api/founder/journey").json()["accounts"] if a["name"] == "MoveCo")["stage"] == "Meeting booked"
    assert c.post("/api/founder/journey/stage", json={"key": "c:nope", "stage": "Paused"}).status_code == 404
    db["fd_deals"].delete_many({"tenant_id": T})
    db["fd_journey_state"].delete_many({"tenant_id": T})
    db["crm_integrations"].delete_many({"tenant_id": T})


def test_journey_tab_b2c_and_roles():
    assert _client({"id": T, "mode": "b2c", "currency": "INR"}).get("/api/founder/journey").status_code == 404
    assert _client({"id": T, "mode": "hybrid", "currency": "INR"}).get("/api/founder/journey", params={"view": "b2c"}).status_code == 404
    assert _client({"id": T, "mode": "b2b", "currency": "INR"}, "viewer").post(
        "/api/founder/journey/stage", json={"key": "x", "stage": "Paused"}).status_code == 403


@pytest.mark.parametrize("channel", ["email", "whatsapp"])
def test_founder_journey_messages_wait_for_approval(channel, monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("must not send")
    monkeypatch.setattr(eng, "_send_email", boom)
    import whatsapp_dispatch
    monkeypatch.setattr(whatsapp_dispatch, "send_whatsapp_text", boom)
    lid = _lead(email="fd@appr.example", phone="+91 90000 55555", opted_in=True, consent_whatsapp=True)
    sid = _step(lid, channel, origin="founder_dashboard")
    res = asyncio.run(eng._send_one(db["lead_touchpoint_log"].find_one({"id": sid}, {"_id": 0})))
    assert _status(sid) == "awaiting_approval"
    from bson import ObjectId
    q = db["pending_outreach"].find_one({"_id": ObjectId(res["awaiting_approval"])})
    assert q["status"] == "awaiting_owner_approval" and q["channel"] == channel
    db["pending_outreach"].delete_one({"_id": q["_id"]})
