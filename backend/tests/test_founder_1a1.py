"""Founder dashboard 1A-1: known answers, accuracy rules, isolation, roles, CSV import."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from deps import db, get_current_user
from routes import founder
from routes.tenants import get_active_tenant
from services.connectors import csv_import
from services.metrics import calc, checks, definitions, narrate
from services.metrics import repository as repo
from services.metrics import service as svc
from services.metrics.money import fmt, ratio_display, to_minor

L = 100_000 * 100
DAY = date(2026, 12, 26)


def _tenant(mode="b2b", currency="INR"):
    tid = f"ten_fdtest_{uuid.uuid4().hex[:8]}"
    db["tenants"].insert_one({"id": tid, "name": "FD test", "mode": mode, "currency": currency})
    return {"id": tid, "mode": mode, "currency": currency, "_member_role": "owner"}


@pytest.fixture
def cleanup():
    made = []
    yield made
    for tid in made:
        db["tenants"].delete_many({"id": tid})
        for name in list(repo.UNIQUE_KEYS) + repo.PLAIN:
            db[name].delete_many({"tenant_id": tid})


def _ctx(t, view=None, day=DAY):
    return svc.Ctx(t, view, today=day)


def _deal(i, value_l, status="won", won="2026-12-10", prob=1.0, exp=None, **kw):
    return {"source": "csv:deals", "source_id": f"d{i}", "name": f"Deal {i}", "stage": status.title(), "status": status,
            "value_minor": int(value_l * L), "currency": "INR", "probability": prob,
            "won_date": won if status == "won" else None, "expected_close": exp, **kw}


# ── known answers ───────────────────────────────────────────────────
def test_b2b_known_answer(cleanup):
    t = _tenant("b2b")
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 30.0), _deal(2, 18.2),
                                           _deal(3, 8.0, "open", prob=0.8, exp="2026-12-29"),
                                           _deal(4, 6.0, "open", prob=0.5, exp="2026-12-30"),
                                           _deal(5, 11.0, "open", prob=0.8, exp="2027-01-09")])
    repo.upsert_many(t["id"], "fd_targets", [{"month": "2026-12", "metric": "revenue", "amount_minor": 60 * L, "currency": "INR"}])
    res = svc.compute(_ctx(t))
    assert res["revenue"]["value"] == int(48.2 * L)
    assert res["forecast"]["value"] == int(57.6 * L) and res["forecast"]["display"] == "₹57.6 L"
    assert res["target_minor"] - res["forecast"]["value"] == int(2.4 * L)
    head = founder._headline(_ctx(t), res)
    assert head["title"] == "December is heading for ₹57.6 L, ₹2.4 L short of target"
    assert head["sub"] == "Closing Deal 3 and Deal 4 before month end would put you above it."


def test_b2c_known_answer(cleanup):
    t = _tenant("b2c")
    cleanup.append(t["id"])
    tx = [{"source": "csv:orders", "source_id": "o1", "kind": "order", "status": "paid", "amount_minor": int(80.0 * L),
           "currency": "INR", "date": "2026-12-05"},
          {"source": "csv:orders", "source_id": "o2", "kind": "order", "status": "paid", "amount_minor": int(2.6 * L),
           "currency": "INR", "date": "2026-12-20"},
          {"source": "csv:orders", "source_id": "r1", "kind": "refund", "status": "refunded", "amount_minor": int(1.0 * L),
           "currency": "INR", "date": "2026-12-21"},
          {"source": "csv:orders", "source_id": "o3", "kind": "order", "status": "cancelled", "amount_minor": int(5 * L),
           "currency": "INR", "date": "2026-12-22"}]
    repo.upsert_many(t["id"], "fd_transactions", tx)
    res = svc.compute(_ctx(t))
    assert res["revenue"]["value"] == int(81.6 * L)
    assert round(res["forecast"]["value"] / L, 1) == 97.3


def test_marketing_return():
    assert calc.marketing_return(int(1.2 * L), int(1.8 * L)) == 0.67
    assert calc.marketing_return(int(1.2 * L), 0) is None
    assert calc.marketing_return(int(1.2 * L), None) is None
    assert ratio_display(0.67) == "0.67×" and ratio_display(11.45) == "11.5×"


def test_money_formats():
    assert fmt(int(57.6 * L), "INR") == "₹57.6 L" and fmt(142 * 10 ** 7 * 100 // 100, "INR") == "₹1.42 Cr"
    assert fmt(2_000_000, "INR") == "₹20,000" and fmt(125_000_000, "USD") == "$1.3M"
    assert to_minor("₹1,20,000.50") == 12_000_050 and to_minor("abc") is None


# ── accuracy rules ──────────────────────────────────────────────────
def test_same_person_meta_and_web_form_is_one_lead(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_leads", [
        {"source": "csv:leads", "source_id": "m1", "email": "Asha.Rao@Gmail.com", "phone": "+91 98765 43210",
         "created_date": "2026-12-03", "channel": "meta_paid"},
        {"source": "aria", "source_id": "w1", "email": "asharao@gmail.com", "phone": None,
         "created_date": "2026-12-04", "channel": "unknown"},
        {"source": "csv:leads", "source_id": "x", "email": None, "phone": "098765 43210", "created_date": "2026-12-05",
         "channel": "unknown"}])
    res = svc.compute(_ctx(t))
    assert res["leads"]["value"] == 1 and res["lead_raw"] == 3
    assert res["refs"]["leads"]["rows"][0]["channel"] == "meta_paid"


def test_channel_revenue_including_unknown_and_existing_equals_total(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_leads", [{"source": "csv:leads", "source_id": "l1", "email": "a@x.example",
                                            "created_date": "2026-12-01", "channel": "google_paid"}])
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 5.0, lead_email="a@x.example"), _deal(2, 3.0),
                                           _deal(3, 2.0, deal_type="renewal"),
                                           _deal(4, 1.0, won="2026-11-02", lead_email="b@x.example"),
                                           _deal(5, 4.0, lead_email="b@x.example")])
    res = svc.compute(_ctx(t))
    by = {c["channel"]: c["revenue"]["minor"] for c in res["channels"]}
    assert by["google_paid"] == 5 * L and by["unknown"] == 3 * L and by["existing_customers"] == 6 * L
    assert res["channel_sum_minor"] == res["revenue"]["value"] == 14 * L


def test_records_behind_each_number_add_up(cleanup):
    t = _tenant("hybrid")
    cleanup.append(t["id"])
    from services.metrics import demo_seed  # same shape, but into a test tenant
    demo_seed.DEMO_TENANT, old = t["id"], demo_seed.DEMO_TENANT
    try:
        demo_seed.seed(DAY)
    finally:
        demo_seed.DEMO_TENANT = old
    db["fd_settings"].update_one({"tenant_id": t["id"]}, {"$set": {"enabled": False}})
    for name in list(repo.UNIQUE_KEYS):
        db[name].update_many({"tenant_id": t["id"]}, {"$set": {"is_demo": False}})
    res = svc.compute(_ctx(t, "b2b"))
    assert res["revenue"]["value"] == int(48.2 * L) and res["leads"]["value"] == 224
    b2c = svc.compute(_ctx(t, "b2c"))
    assert b2c["revenue"]["value"] == int(81.6 * L) and round(b2c["forecast"]["value"] / L, 1) == 97.3
    assert b2c["channel_sum_minor"] == b2c["revenue"]["value"] and b2c["likely_value"]["display"] == "₹10.1 L"
    q90 = svc.compute(_ctx(t, "b2b"), svc.last_90(_ctx(t, "b2b")))
    assert {c["channel"]: c["revenue"]["minor"] for c in q90["channels"]}["linkedin_outreach"] == int(36.4 * L)
    for ref, item in res["refs"].items():
        key = item["amount_key"]
        total = sum(r[key] for r in item["rows"]) if key else len(item["rows"])
        assert total == item["total"], ref
    assert res["refs"]["revenue"]["total"] == res["revenue"]["value"]
    assert res["refs"]["likely_value"]["total"] == res["likely_value"]["value"]


def test_failed_or_old_sync_is_stale_and_keeps_last_good_value(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [{**_deal(1, 10.0), "source": "google_ads"}])
    old = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    repo.insert(t["id"], "fd_sync_runs", {"id": "r1", "source": "Google Ads", "kind": "connector", "started": old,
                                         "finished": old, "result": "ok"})
    repo.insert(t["id"], "fd_sync_runs", {"id": "r2", "source": "Google Ads", "kind": "connector",
                                         "started": repo.now_iso(), "finished": repo.now_iso(), "result": "failed",
                                         "error": "token expired"})
    res = svc.compute(_ctx(t))
    assert res["revenue"]["status"] == "stale" and res["revenue"]["value"] == 10 * L
    assert res["revenue"]["reason"].startswith("Google Ads data is from ")


def test_missing_data_is_null_not_zero(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    res = svc.compute(_ctx(t))
    for k in ("revenue", "forecast", "leads", "marketing_return", "open_pipeline", "likely_value"):
        assert res[k]["value"] is None and res[k]["status"] == "not_connected" and res[k]["reason"], k


def test_mixed_currencies_never_added_without_rate(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 10.0), {**_deal(2, 0), "value_minor": 500_000, "currency": "USD"}])
    res = svc.compute(_ctx(t))
    assert res["revenue"]["value"] == 10 * L and res["revenue"]["status"] == "partial"
    assert res["revenue"]["separate_currencies"][0]["currency"] == "USD"
    repo.upsert_many(t["id"], "fd_fx_rates", [{"date": "2026-12-09", "base": "USD", "quote": "INR", "rate": 85.0}])
    res = svc.compute(_ctx(t))
    assert res["revenue"]["value"] == 10 * L + 500_000 * 85 and res["revenue"]["status"] == "ok"
    assert res["revenue"]["rates_used"][0]["date"] == "2026-12-09"


def test_timezone_change_recalculates_from_utc(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [{**_deal(1, 7.0), "won_date": None, "won_at": "2026-11-30T20:00:00+00:00"}])
    repo.save_settings(t["id"], {"timezone": "Asia/Kolkata"})
    assert svc.compute(_ctx(t))["revenue"]["value"] == 7 * L
    repo.save_settings(t["id"], {"timezone": "UTC"})
    assert svc.compute(_ctx(t))["revenue"]["value"] is not None
    assert svc.compute(_ctx(t))["revenue"]["value"] == 0


def test_checks_mismatch_and_odd_jump():
    assert checks.reconcile(100, 102, 1.0)["result"] == "mismatch"
    assert checks.reconcile(100, 100.5, 1.0)["result"] == "match"
    assert checks.reconcile(None, 5, 1.0)["result"] == "not_compared"
    assert checks.odd_jump([10] * 28, 31)["odd"] and checks.odd_jump([10] * 28, 3)["odd"]
    assert not checks.odd_jump([10] * 28, 25)["odd"]


# ── Claude text guard ───────────────────────────────────────────────
def test_invented_figure_is_rejected():
    display = {"forecast": "₹57.6 L", "gap": "₹2.4 L"}
    ok, why = narrate.validate("You are heading for {{forecast}}, about 4% short.", set(display))
    assert not ok and why == "typed digit"
    ok, why = narrate.validate("Heading for {{forecast}} and {{cash}}.", set(display))
    assert not ok and "unknown placeholder" in why
    answers = iter(["You will make 58 lakh.", "Still short by {{runway}}."])
    out = narrate.explain({}, display, "x", "Heading for {{forecast}}.", ask=lambda: next(answers))
    assert out == {"text": "Heading for ₹57.6 L.", "source": "template", "rejected": ["typed digit",
                                                                                     "unknown placeholder: ['runway']"]}
    ok_out = narrate.explain({}, display, "x", "t", ask=lambda: "You are {{gap}} short of target.")
    assert ok_out["text"] == "You are ₹2.4 L short of target." and ok_out["source"] == "claude"


# ── definitions ─────────────────────────────────────────────────────
def test_definition_versions_and_snapshots_keep_old_version(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 1.0)])
    svc.save_snapshots(svc.compute(_ctx(t)))
    assert definitions.approve(t["id"], "revenue_b2b", 1, "owner@x.example")
    definitions.new_version(t["id"], "revenue_b2b", "Changed meaning", [])
    cur = definitions.current(t["id"])["revenue_b2b"]
    assert cur["version"] == 2 and cur["approved_by"] is None
    snap = repo.find_one(t["id"], "fd_metric_snapshots", {"metric": "revenue"})
    assert snap["definition_version"] == 1


# ── CSV import ──────────────────────────────────────────────────────
DEALS_CSV = (b"Deal ID,Deal Name,Stage,Amount,Close Date,Won Date,Probability\n"
             b"A1,Acme,Closed Won,\"1,00,000\",,2026-12-03,\n"
             b"A2,Beta,Proposal,50000,2026-12-28,,50%\n"
             b"A3,Gamma,Closed Won,oops,,2026-12-04,\n"
             b"A4,Delta,Closed Won,9000,,,\n")


def test_csv_preview_mapping_and_row_errors():
    p = csv_import.parse("deals", DEALS_CSV, None, "YYYY-MM-DD", "INR")
    assert p["mapping"]["id"] == "Deal ID" and p["mapping"]["value"] == "Amount" and not p["missing_fields"]
    assert len(p["rows"]) == 2 and [e["row"] for e in p["errors"]] == [4, 5]
    assert p["rows"][1]["probability"] == 0.5 and p["rows"][0]["status"] == "won"


def test_csv_import_twice_keeps_totals_and_undo_restores(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    p = csv_import.parse("deals", DEALS_CSV, None, "YYYY-MM-DD", "INR")
    b1 = csv_import.commit(t["id"], "deals", p, "o@x.example", "d.csv")
    first = svc.compute(_ctx(t))["revenue"]["value"]
    csv2 = DEALS_CSV.replace(b"\"1,00,000\"", b"200000")
    b2 = csv_import.commit(t["id"], "deals", csv_import.parse("deals", csv2, None, "YYYY-MM-DD", "INR"), "o", "d2.csv")
    b3 = csv_import.commit(t["id"], "deals", csv_import.parse("deals", csv2, None, "YYYY-MM-DD", "INR"), "o", "d3.csv")
    assert b3["created"] == 0 and b3["updated"] == 2
    assert repo.find(t["id"], "fd_deals").__len__() == 2
    assert svc.compute(_ctx(t))["revenue"]["value"] == 200000 * 100
    csv_import.undo(t["id"], b3["id"])
    csv_import.undo(t["id"], b2["id"])
    assert svc.compute(_ctx(t))["revenue"]["value"] == first == 100000 * 100
    assert csv_import.undo(t["id"], b1["id"])["removed"] == 2
    assert svc.compute(_ctx(t))["revenue"]["value"] is None


# ── isolation + roles through the API ───────────────────────────────
def _client(tenant, role):
    app = FastAPI()
    app.include_router(founder.router)
    app.dependency_overrides[get_active_tenant] = lambda: {**tenant, "_member_role": role}
    app.dependency_overrides[get_current_user] = lambda: {"email": f"{role}@x.example"}
    return TestClient(app)


def test_tenant_isolation(cleanup):
    a, b = _tenant(), _tenant()
    cleanup += [a["id"], b["id"]]
    repo.upsert_many(a["id"], "fd_deals", [_deal(1, 9.0, won=DAY.replace(day=1).isoformat())])
    batch = csv_import.commit(a["id"], "deals", csv_import.parse("deals", DEALS_CSV, None, "YYYY-MM-DD", "INR"), "o", "a.csv")
    cb = _client(b, "owner")
    assert cb.get("/api/founder/records", params={"ref": "revenue"}).json()["rows"] == []
    assert cb.post(f"/api/founder/import/{batch['id']}/undo").status_code == 404
    exported = cb.get("/api/founder/export").json()
    assert all(r["tenant_id"] == b["id"] for rows in exported.values() for r in rows)
    assert repo.find(a["id"], "fd_import_batches", {"id": batch["id"]})[0]["status"] == "active"


@pytest.mark.parametrize("role,path,method,code", [
    ("viewer", "/api/founder/today", "get", 200),
    ("member", "/api/founder/pipeline", "get", 200),
    ("member", "/api/founder/sources", "get", 403),
    ("viewer", "/api/founder/sources", "get", 403),
    ("viewer", "/api/founder/sync", "post", 403),
    ("member", "/api/founder/settings", "post", 403),
    ("admin", "/api/founder/export", "get", 403),
    ("owner", "/api/founder/export", "get", 200),
    ("admin", "/api/founder/sources", "get", 200),
])
def test_roles(cleanup, role, path, method, code):
    t = _tenant()
    cleanup.append(t["id"])
    c = _client(t, role)
    r = c.post(path, json={}) if method == "post" else c.get(path)
    assert r.status_code == code, r.text


def test_records_csv_export_and_enable_needs_confirmed_timezone(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 2.0, won=date.today().replace(day=1).isoformat())])
    c = _client(t, "owner")
    r = c.get("/api/founder/records", params={"ref": "revenue", "format": "csv"})
    assert r.status_code == 200 and "d1" in r.text
    assert c.post("/api/founder/settings", json={"enabled": True}).status_code == 400
    assert c.post("/api/founder/settings", json={"timezone": "Mars/Base"}).status_code == 400
    s = c.post("/api/founder/settings", json={"timezone": "Asia/Kolkata", "confirm_timezone": True, "enabled": True}).json()
    assert s["enabled"] and s["timezone_confirmed"]


def test_demo_rows_never_appear_in_real_workspace(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [{**_deal(1, 5.0), "is_demo": True}])
    assert svc.compute(_ctx(t))["revenue"]["value"] is None


# ── fixes after iteration 182 ───────────────────────────────────────
def test_waiting_for_reply_deal_is_a_decision_even_if_not_stuck(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    repo.upsert_many(t["id"], "fd_deals", [_deal(1, 8.0, "open", prob=0.8, exp="2026-12-29", next_step="Send terms")])
    repo.upsert_many(t["id"], "fd_deal_activities", [{"source": "csv:activities", "source_id": "a1", "deal_id": "d1",
                                                      "type": "email", "direction": "inbound", "date": "2026-12-24"}])
    ds = founder._decisions(_ctx(t), svc.compute(_ctx(t)))
    assert ds[0]["title"] == "Deal 1 is waiting for your reply" and "2 days" in ds[0]["reason"]


def test_budget_move_uses_unrounded_returns():
    meta = {"return": 0.67, "ratio_exact": 1.2 / 1.8}
    linkedin = {"return": 11.45, "ratio_exact": 12.6 / 1.1}
    est = calc.simulate_move(meta, linkedin, int(0.9 * L))
    assert fmt(est, "INR") == "₹4.6 L"


def test_undone_import_leaves_sync_status(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    b = csv_import.commit(t["id"], "deals", csv_import.parse("deals", DEALS_CSV, None, "YYYY-MM-DD", "INR"), "o", "a.csv")
    csv_import.undo(t["id"], b["id"])
    assert "CSV: deals" not in checks.freshness(repo.find(t["id"], "fd_sync_runs"))


def test_whatif_is_not_saved(cleanup):
    t = _tenant()
    cleanup.append(t["id"])
    out = _client(t, "member").post("/api/founder/channels/whatif",
                                    json={"text": "Meta Ads, 180000, 74, 1, 120000\nbad line"}).json()
    assert out["rows"][0]["return"] == 0.67 and out["errors"][0]["line"] == 2 and out["saved"] is False
    assert out["title"] == "You are losing money on Meta Ads"
    assert repo.find(t["id"], "fd_ad_spend_daily") == [] and repo.find(t["id"], "fd_metric_snapshots") == []
