"""Founder dashboard Phase 2 (email reports, early warnings) + HubSpot read-only."""
import asyncio
import uuid
from datetime import date, datetime, timezone

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from deps import db, get_current_user
from routes import founder_ops
from routes.tenants import get_active_tenant
from security.encryption import encrypt
from services.connectors import hubspot as hs
from services.metrics import reports as rep
from services.metrics import repository as repo
from services.metrics import service as svc
from services.metrics import warnings as warn
from email_delivery import DeliveryResult

L = 100_000 * 100
DAY = date(2026, 12, 26)


def _tenant(mode="b2b"):
    tid = f"ten_fdp2_{uuid.uuid4().hex[:8]}"
    db["tenants"].insert_one({"id": tid, "name": "P2 test", "mode": mode, "currency": "INR"})
    repo.save_settings(tid, {"enabled": True, "timezone_confirmed": True})
    return {"id": tid, "name": "P2 test", "mode": mode, "currency": "INR", "_member_role": "owner"}


@pytest.fixture
def made():
    out = []
    yield out
    for tid in out:
        db["tenants"].delete_many({"id": tid})
        for name in list(repo.UNIQUE_KEYS) + repo.PLAIN:
            db[name].delete_many({"tenant_id": tid})


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(rep, "_send", lambda to, s, b, p: sent.append((to, s, b, p)) or DeliveryResult(True, "sent"))
    return sent


def _deal(i, value_l, status="won", won="2026-12-10", prob=1.0, exp=None, src="csv:deals"):
    return {"source": src, "source_id": f"d{i}", "name": f"Deal {i}", "stage": status.title(), "status": status,
            "value_minor": int(value_l * L), "currency": "INR", "probability": prob,
            "won_date": won if status == "won" else None, "expected_close": exp, "next_step": "call"}


def _b2b(t, target_l=60):
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 30.0), _deal(2, 18.2), _deal(3, 8.0, "open", prob=0.8, exp="2026-12-29"),
                                           _deal(4, 6.0, "open", prob=0.5, exp="2026-12-30")])
    repo.upsert_many(t["id"], "fd_targets", [{"month": "2026-12", "metric": "revenue", "amount_minor": target_l * L,
                                              "currency": "INR"}])


def _ctx(t, day=DAY):
    return svc.Ctx(t, None, today=day)


# ── early warnings ─────────────────────────────────────────────────
def test_forecast_below_target_warning_known_answer(made):
    t = _tenant(); made.append(t["id"]); _b2b(t)
    ctx = _ctx(t)
    ws = warn.evaluate(ctx, svc.compute(ctx))
    f = next(w for w in ws if w["kind"] == "forecast_below_target")
    assert f["money_minor"] == int(2.4 * L) and f["severity"] == "medium" and not f["held"]
    assert f["title"] == "December is heading for ₹57.6 L, ₹2.4 L short of target"
    assert not any(w["kind"] == "gap_not_closable" for w in ws)  # 48.2 + 8 + 6 = 62.2 >= 60


def test_gap_not_closable_and_no_warning_above_target(made):
    t = _tenant(); made.append(t["id"]); _b2b(t, target_l=70)
    ctx = _ctx(t)
    ws = warn.evaluate(ctx, svc.compute(ctx))
    g = next(w for w in ws if w["kind"] == "gap_not_closable")
    assert g["money_minor"] == int(7.8 * L) and g["severity"] == "high"
    t2 = _tenant(); made.append(t2["id"]); _b2b(t2, target_l=50)
    ctx2 = _ctx(t2)
    assert not [w for w in warn.evaluate(ctx2, svc.compute(ctx2)) if w["kind"].startswith(("forecast", "gap"))]


def test_losing_channel_and_held_when_tools_disagree(made):
    t = _tenant(); made.append(t["id"]); _b2b(t)
    repo.upsert_many(t["id"], "fd_ad_spend_daily", [{"source": "csv:ad_spend", "campaign": "c", "date": "2026-12-05",
                                                     "channel": "meta_paid", "spend_minor": 2 * L, "currency": "INR"}])
    ctx = _ctx(t)
    lose = next(w for w in warn.evaluate(ctx, svc.compute(ctx)) if w["kind"] == "losing_channel")
    assert lose["title"] == "Meta Ads is losing money" and not lose["held"]
    repo.upsert_many(t["id"], "fd_source_totals", [{"metric": "revenue", "source": "CRM", "period": "2026-12",
                                                    "amount_minor": 40 * L, "segment": "b2b"}])
    ws = warn.evaluate(ctx, svc.compute(ctx))
    assert all(w["held"] for w in ws if w["kind"] in ("forecast_below_target", "losing_channel"))
    assert any(w["kind"] == "mismatch" for w in ws)


def test_b2c_forecast_warning_waits_for_five_days(made):
    t = _tenant("b2c"); made.append(t["id"])
    repo.upsert_many(t["id"], "fd_transactions", [{"source": "csv:orders", "source_id": "o1", "kind": "order",
                                                   "status": "paid", "amount_minor": L, "currency": "INR", "date": "2026-12-02"}])
    repo.upsert_many(t["id"], "fd_targets", [{"month": "2026-12", "metric": "revenue", "amount_minor": 99 * L, "currency": "INR"}])
    early = _ctx(t, date(2026, 12, 3))
    assert not warn.evaluate(early, svc.compute(early))
    later = _ctx(t, date(2026, 12, 6))
    assert any(w["kind"] == "forecast_below_target" for w in warn.evaluate(later, svc.compute(later)))


def test_record_keeps_first_seen_and_resolves(made):
    t = _tenant(); made.append(t["id"]); _b2b(t)
    ctx = _ctx(t)
    first = warn.record(ctx, warn.evaluate(ctx, svc.compute(ctx)))
    again = warn.record(ctx, warn.evaluate(ctx, svc.compute(ctx)))
    assert first[0]["first_seen"] == again[0]["first_seen"]
    repo.upsert_many(t["id"], "fd_targets", [{"month": "2026-12", "metric": "revenue", "amount_minor": 50 * L, "currency": "INR"}])
    assert warn.record(ctx, warn.evaluate(ctx, svc.compute(ctx))) == []
    assert repo.find(t["id"], "fd_warnings", {"active": False})


# ── reports ────────────────────────────────────────────────────────
def test_report_uses_dashboard_figures_and_audience_rules(made):
    t = _tenant(); made.append(t["id"]); _b2b(t)
    res = svc.compute(_ctx(t))
    f = rep.build(t, "founder", "weekly", DAY)
    by = {x["metric"]: x for x in f["figures"]}
    assert by["revenue"]["value"] == res["revenue"]["value"] and by["forecast"]["display"] == "₹57.6 L"
    assert f["warnings"] and f["channels"] is not None
    inv = rep.build(t, "investor", "weekly", DAY)
    assert inv["decisions"] == [] and inv["channels"] == [] and inv["warnings"] == []
    assert "ad_spend" not in {x["metric"] for x in inv["figures"]}
    assert "Deal 3" not in rep.render(inv)


def test_monthly_report_is_previous_month_and_period_keys(made):
    t = _tenant(); made.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 10.0, won="2026-11-20"), _deal(2, 5.0, won="2026-12-02")])
    snap = rep.build(t, "founder", "monthly", date(2027, 1, 1))
    assert snap["as_of"] == "2026-12-31" and snap["figures"][0]["value"] == 5 * L
    assert rep.period_key("monthly", date(2027, 1, 1)) == "monthly:2026-12"
    assert rep.period_key("weekly", date(2026, 12, 28)) == "weekly:2026-W53"
    assert "forecast" not in {x["metric"] for x in snap["figures"]}


def _recipient(t, email="inv@fund.co", audience="investor", status="active", frequency="weekly"):
    doc = {"id": f"rcp_{uuid.uuid4().hex[:8]}", "email": email, "audience": audience, "frequency": frequency,
           "status": status, "alerts": audience == "founder", "confirm_token": rep.new_token(),
           "unsubscribe_token": rep.new_token()}
    return repo.insert(t["id"], "fd_report_recipients", doc)


def test_scheduled_send_happens_once_and_retries_failures(made, outbox, monkeypatch):
    t = _tenant(); made.append(t["id"]); _b2b(t)
    r = _recipient(t)
    assert rep.send_scheduled(t, r, "weekly", DAY) == "sent"
    assert rep.send_scheduled(t, r, "weekly", DAY) is None
    assert len(outbox) == 1 and "unsubscribe?token=" in outbox[0][2]
    stored = repo.find_one(t["id"], "fd_report_sends", {"recipient_id": r["id"]})
    assert stored["snapshot"]["figures"][0]["value"] == int(48.2 * L)
    r2 = _recipient(t, "b@fund.co")
    monkeypatch.setattr(rep, "_send", lambda *a: DeliveryResult(False, "failed"))
    for _ in range(4):
        rep.send_scheduled(t, r2, "weekly", DAY)
    assert repo.find_one(t["id"], "fd_report_sends", {"recipient_id": r2["id"]})["attempts"] == 3


def test_run_tenant_sends_due_reports_and_alerts_once(made, outbox, monkeypatch):
    import email_switch
    monkeypatch.setattr(email_switch, "is_enabled", lambda: False)
    t0 = _tenant(); made.append(t0["id"]); _b2b(t0); _recipient(t0, "me@co.in", "founder")
    assert founder_ops.run_tenant(t0, datetime(2026, 12, 28, 3, 0, tzinfo=timezone.utc)) == {"alerts": 0, "reports": 0}
    monkeypatch.setattr(email_switch, "is_enabled", lambda: True)
    t = _tenant(); made.append(t["id"]); _b2b(t)
    _recipient(t, "me@co.in", "founder")
    _recipient(t, "pending@co.in", "investor", status="pending_confirmation")
    _recipient(t, "gone@co.in", "investor", status="unsubscribed")
    monday = datetime(2026, 12, 28, 3, 0, tzinfo=timezone.utc)  # Monday 08:30 in Kolkata
    out = founder_ops.run_tenant(t, monday)
    founder_ops.run_tenant(t, monday)
    to = [x[0] for x in outbox]
    assert "pending@co.in" not in to and "gone@co.in" not in to
    assert out == {"alerts": 1, "reports": 1} and to.count("me@co.in") == 2  # forecast short of target -> one alert email, then never again


def _api(tenant, role="owner"):
    app = FastAPI()
    app.include_router(founder_ops.router)
    app.dependency_overrides[get_active_tenant] = lambda: {**tenant, "_member_role": role}
    app.dependency_overrides[get_current_user] = lambda: {"email": "owner@co.in"}
    return TestClient(app)


def test_recipient_confirm_unsubscribe_roles_and_isolation(made, outbox):
    a, b = _tenant(), _tenant(); made += [a["id"], b["id"]]
    ca = _api(a)
    r = ca.post("/api/founder/reports/recipients", json={"email": "Inv@Fund.co", "audience": "investor", "frequency": "monthly"})
    assert r.status_code == 200 and r.json()["recipient"]["status"] == "pending_confirmation"
    assert "confirm_token" not in r.json()["recipient"] and len(outbox) == 1
    me = ca.post("/api/founder/reports/recipients", json={"email": "owner@co.in", "audience": "founder"}).json()
    assert me["recipient"]["status"] == "active" and len(outbox) == 1
    rid = r.json()["recipient"]["id"]
    assert _api(b).patch(f"/api/founder/reports/recipients/{rid}", json={"audience": "founder"}).status_code == 404
    assert _api(b).get("/api/founder/reports").json()["recipients"] == []
    assert _api(a, "member").get("/api/founder/reports").status_code == 403
    assert _api(a, "viewer").post("/api/founder/hubspot/sync").status_code == 403
    doc = repo.find_one(a["id"], "fd_report_recipients", {"id": rid})
    assert "Yes, send me" in ca.get("/api/founder/reports/confirm", params={"token": doc["confirm_token"]}).text
    assert repo.find_one(a["id"], "fd_report_recipients", {"id": rid})["status"] == "pending_confirmation"
    assert "Confirmed" in ca.post("/api/founder/reports/confirm", data={"token": doc["confirm_token"]}).text
    assert repo.find_one(a["id"], "fd_report_recipients", {"id": rid})["status"] == "active"
    ca.get("/api/founder/reports/unsubscribe", params={"token": doc["unsubscribe_token"]})
    assert repo.find_one(a["id"], "fd_report_recipients", {"id": rid})["status"] == "unsubscribed"
    assert "not valid" in ca.get("/api/founder/reports/confirm", params={"token": "x" * 30}).text


def test_demo_workspace_never_sends_or_connects():
    demo = {"id": svc.DEMO_TENANT, "name": "Demo", "mode": "hybrid", "currency": "INR"}
    c = _api(demo)
    assert c.post("/api/founder/reports/recipients", json={"email": "a@b.co", "audience": "founder"}).status_code == 409
    assert c.post("/api/founder/reports/send-test", json={}).status_code == 409
    assert c.post("/api/founder/hubspot/connect", json={"token": "pat-na1-xxxxxxxxxxxx"}).status_code == 409


# ── HubSpot ────────────────────────────────────────────────────────
RAW_DEALS = [
    {"id": "101", "properties": {"dealname": "Acme renewal", "amount": "500000", "dealstage": "closedwon", "pipeline": "default",
                                 "hs_is_closed": "true", "hs_is_closed_won": "true", "closedate": "2026-12-10T20:00:00Z",
                                 "hs_lastmodifieddate": "2026-12-11T10:00:00Z", "dealtype": "existingbusiness"},
     "propertiesWithHistory": {"dealstage": [{"value": "closedwon", "timestamp": "2026-12-10T20:00:00Z"},
                                             {"value": "appointmentscheduled", "timestamp": "2026-11-01T09:00:00Z"}]}},
    {"id": "102", "properties": {"dealname": "Beta pilot", "amount": "800000.50", "dealstage": "qualifiedtobuy",
                                 "pipeline": "default", "hs_is_closed": "false", "hs_is_closed_won": "false",
                                 "hs_deal_stage_probability": "0.4", "closedate": "2026-12-30T18:45:00Z",
                                 "hs_lastmodifieddate": "2026-12-20T10:00:00Z", "notes_last_updated": "2026-12-19T08:00:00Z"}},
    {"id": "103", "properties": {"dealname": "Lost one", "amount": "100", "dealstage": "closedlost", "pipeline": "default",
                                 "hs_is_closed": "true", "hs_is_closed_won": "false", "hs_lastmodifieddate": "2026-12-01T10:00:00Z"}},
    {"id": "104", "properties": {"dealname": "No amount", "amount": None, "dealstage": "qualifiedtobuy", "pipeline": "default"}},
]
PIPES = {"results": [{"id": "default", "stages": [{"id": "appointmentscheduled", "label": "Meeting booked"},
                                                  {"id": "qualifiedtobuy", "label": "Qualified"},
                                                  {"id": "closedwon", "label": "Closed won"},
                                                  {"id": "closedlost", "label": "Closed lost"}]}]}


def _transport(calls, status=200):
    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path))
        assert req.method == "GET" or req.url.path.endswith(("/search", "/batch/read")), "HubSpot must stay read-only"
        if status != 200:
            return httpx.Response(status)
        p = req.url.path
        if p == "/crm/v3/pipelines/deals":
            return httpx.Response(200, json=PIPES)
        if p == "/crm/v3/objects/deals" and req.url.params.get("archived") == "true":
            return httpx.Response(200, json={"results": [{"id": "999"}]})
        if p == "/crm/v3/objects/deals":
            return httpx.Response(200, json={"results": [{"id": d["id"]} for d in RAW_DEALS]})
        if p == "/crm/v3/objects/deals/search":
            return httpx.Response(200, json={"results": [{"id": "102"}]})
        if p == "/crm/v3/objects/deals/batch/read":
            import json as _j
            want = {i["id"] for i in _j.loads(req.content)["inputs"]}
            return httpx.Response(200, json={"results": [d for d in RAW_DEALS if d["id"] in want]})
        if p == "/crm/v4/associations/deals/contacts/batch/read":
            return httpx.Response(200, json={"results": [{"from": {"id": "102"}, "to": [{"toObjectId": 7}]}]})
        if p == "/crm/v4/associations/deals/companies/batch/read":
            return httpx.Response(200, json={"results": [{"from": {"id": "102"}, "to": [{"toObjectId": 9}]}]})
        if p == "/crm/v3/objects/contacts/batch/read":
            return httpx.Response(200, json={"results": [{"id": "7", "properties": {"email": "Ravi@Beta.io", "firstname": "Ravi"}}]})
        if p == "/crm/v3/objects/companies/batch/read":
            return httpx.Response(200, json={"results": [{"id": "9", "properties": {"name": "Beta Ltd"}}]})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def _connect(t):
    repo.update(t["id"], "fd_connections", {"provider": "hubspot"},
                {"provider": "hubspot", "token_enc": encrypt("pat-test-token-123"), "high_water_ms": None}, upsert=True)


def test_hubspot_full_sync_maps_deals_and_replaces_csv(made):
    t = _tenant(); made.append(t["id"]); _b2b(t)
    _connect(t)
    calls = []
    out = asyncio.run(hs.run_sync(t["id"], "full", _transport(calls)))
    assert out == {"ok": True, "records_read": 4, "deals_saved": 3, "skipped_no_amount": 1, "removed": 1}
    deals = {d["source_id"]: d for d in repo.find(t["id"], "fd_deals", {"source": "hubspot"})}
    won, open_ = deals["101"], deals["102"]
    assert won["status"] == "won" and won["value_minor"] == 500000 * 100 and won["won_at"].startswith("2026-12-10T20:00")
    assert open_["stage"] == "Qualified" and open_["probability"] == 0.4 and open_["value_minor"] == 80000050
    assert open_["expected_close"] == "2026-12-31"  # 18:45 UTC on the 30th is the 31st in Kolkata
    assert open_["lead_email"] == "ravi@beta.io" and open_["company"] == "Beta Ltd" and deals["103"]["status"] == "lost"
    hist = repo.find(t["id"], "fd_deal_stage_history", {"deal_id": "101"}, sort=[("changed_at", 1)])
    assert [h["new_stage"] for h in hist] == ["meeting booked", "closed won"] and hist[1]["old_stage"] == "Meeting booked"
    ctx = _ctx(t)
    res = svc.compute(ctx)
    assert res["revenue"]["value"] == 500000 * 100 and {s["name"] for s in res["revenue"]["sources"]} == {"HubSpot"}
    assert repo.find(t["id"], "fd_deals", {"source": "csv:deals"})  # CSV kept, just not used while connected


def test_hubspot_incremental_uses_search_and_errors_are_safe(made):
    t = _tenant(); made.append(t["id"])
    _connect(t)
    asyncio.run(hs.run_sync(t["id"], "full", _transport([])))
    calls = []
    out = asyncio.run(hs.run_sync(t["id"], "incremental", _transport(calls)))
    assert out["records_read"] == 1 and ("POST", "/crm/v3/objects/deals/search") in calls
    bad = asyncio.run(hs.run_sync(t["id"], "incremental", _transport([], status=401)))
    assert bad == {"ok": False, "error": "HubSpot rejected the access token. Paste a new one."}
    fresh = svc.load(_ctx(t))["fresh"]["HubSpot"]
    assert fresh["stale"] and fresh["last_good"]  # last good figures kept, flagged out of date
    status = _api(t).get("/api/founder/hubspot").json()
    assert status["connected"] and status["deals"] == 3 and "pat-test-token" not in str(status)


def test_hubspot_disconnect_restores_csv_and_schedule(made):
    t = _tenant(); made.append(t["id"]); _b2b(t)
    _connect(t)
    asyncio.run(hs.run_sync(t["id"], "full", _transport([])))
    r = _api(t).delete("/api/founder/hubspot").json()
    assert r["deals_removed"] == 3 and svc.compute(_ctx(t))["revenue"]["value"] == int(48.2 * L)
    now = datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)  # 05:30 Kolkata
    assert hs.due({"last_reread_date": None}, "Asia/Kolkata", now) == "reread"
    assert hs.due({"last_reread_date": "2026-12-26", "last_attempt_at": "2026-12-25T23:30:00+00:00"}, "Asia/Kolkata", now) is None
    assert hs.due({"last_reread_date": "2026-12-26", "last_attempt_at": "2026-12-25T22:00:00+00:00"}, "Asia/Kolkata", now) == "incremental"
