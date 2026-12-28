"""Founder dashboard 1A-1 public API regression (ten_demo): known numbers, roles, CSV import+undo."""
import os
import json
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/founder"
TEN = "ten_demo"
_tok = {}


def _login(email, pw):
    if email in _tok:
        return _tok[email]
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": pw}, timeout=30)
    if r.status_code != 200:
        pytest.skip(f"login failed {email}: {r.status_code} {r.text[:200]}")
    _tok[email] = r.json().get("token") or r.json().get("access_token")
    return _tok[email]


def _h(email="admin@demo.com", pw="Demo1234!"):
    return {"Authorization": f"Bearer {_login(email, pw)}", "X-Tenant-Id": TEN}


# context + today
def test_context():
    r = requests.get(f"{API}/context", headers=_h(), timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["is_demo"] is True and d["mode"] == "hybrid"
    assert "sources" in d["tabs"] and d["can_export_all"] is True


def test_today_b2b():
    d = requests.get(f"{API}/today?view=b2b", headers=_h(), timeout=60).json()
    assert d["headline"]["title"] == "December is heading for ₹57.6 L, ₹2.4 L short of target", d["headline"]
    assert "Kestrel Logistics" in d["headline"]["sub"] and "Auralis Health" in d["headline"]["sub"]
    assert d["revenue"]["display"] == "₹48.2 L"
    assert d["forecast"]["display"] == "₹57.6 L"
    assert d["target"]["display"] == "₹60.0 L"
    k = d["key_numbers"]
    assert k["marketing_return"]["display"] == "5.6×", k["marketing_return"]
    assert k["likely_value"]["display"] == "₹26.5 L"
    assert k["cash_runway"]["value"] is None and k["cash_runway"]["reason"]
    assert k["delivery"]["value"] is None and k["delivery"]["reason"]
    decs = d["decisions"]
    assert decs, "no decisions"
    monies = [((x.get("money") or {}).get("minor") or 0) for x in decs]
    assert monies == sorted(monies, reverse=True)
    titles = [x["title"] for x in decs]
    print(titles)
    assert any("New hot lead: Devika Rao" in t for t in titles)
    print("FLAGS", json.dumps(d["flags"])[:600])


def test_today_b2c_sample_marigold():
    d = requests.get(f"{API}/today?view=b2c", headers=_h(), timeout=60).json()
    from services.metrics.tz import today_local
    day = today_local("Asia/Kolkata")
    import calendar
    expect = round(816000000 / day.day * calendar.monthrange(day.year, day.month)[1] / 1e7, 1)
    assert d["revenue"]["display"] == "₹81.6 L" and d["forecast"]["display"] == f"₹{expect} L"
    assert d["revenue"]["status"] == "mismatch"  # store says 86.3 L before refunds/cancellations


def test_today_combined():
    r = requests.get(f"{API}/today?view=combined", headers=_h(), timeout=60)
    assert r.status_code == 200
    print("COMBINED", r.json()["revenue"], r.json()["headline"])


# records
@pytest.mark.parametrize("ref,total", [("revenue", 482000000), ("likely_value", 264500000)])
def test_records(ref, total):
    d = requests.get(f"{API}/records?ref={ref}&view=b2b", headers=_h(), timeout=60).json()
    assert d["total"] == total, d.get("total")
    assert sum(r["amount_minor"] for r in d["rows"]) == total
    if ref == "revenue":
        assert len(d["rows"]) == 12


def test_records_default_view_revenue():
    d = requests.get(f"{API}/records?ref=revenue", headers=_h(), timeout=60).json()
    print("records revenue default view total", d.get("total"))
    assert d["total"] == 482000000 + 816000000  # hybrid default view is Combined


def test_records_csv():
    r = requests.get(f"{API}/records?ref=revenue&view=b2b&format=csv", headers=_h(), timeout=60)
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    assert len(r.text.strip().splitlines()) == 13


def test_records_unknown():
    assert requests.get(f"{API}/records?ref=nope", headers=_h(), timeout=30).status_code == 404


# channels
def test_channels():
    d = requests.get(f"{API}/channels?view=b2b", headers=_h(), timeout=60).json()
    assert d["title"] == "You are losing money on Meta Ads"
    assert d["adds_up"] is True
    rows = {c["label"]: c for c in d["month"]}
    print({k: ((v.get("revenue") or {}).get("display"), (v.get("spend") or {}).get("display"), v.get("return")) for k, v in rows.items()})
    assert rows["LinkedIn outreach"]["revenue"]["display"] == "₹12.6 L"
    assert rows["Meta Ads"]["revenue"]["display"] == "₹1.2 L"
    assert rows["Referrals"]["scalable"] is False
    assert d["last_90"]


def test_simulate():
    d = requests.get(f"{API}/channels?view=b2b", headers=_h(), timeout=60).json()
    chans = {c["label"]: c for c in d["month"]}
    meta, li = chans["Meta Ads"], chans["LinkedIn outreach"]
    amt = meta["spend"]["minor"] // 2
    r = requests.get(f"{API}/channels/simulate", params={"from_channel": meta["channel"], "to_channel": li["channel"],
                     "amount_minor": amt, "view": "b2b"}, headers=_h(), timeout=60)
    assert r.status_code == 200, r.text
    print("SIM", r.json())
    assert r.json()["estimated_change"]["display"] == "₹4.6 L"
    ref = chans["Referrals"]
    r2 = requests.get(f"{API}/channels/simulate", params={"from_channel": meta["channel"], "to_channel": ref["channel"],
                      "amount_minor": amt}, headers=_h(), timeout=60)
    assert r2.status_code == 400


# pipeline
def test_pipeline():
    d = requests.get(f"{API}/pipeline?view=b2b", headers=_h(), timeout=60).json()
    assert d["title"] == "₹26.5 L is likely from ₹52.0 L open"
    assert len(d["deals"]) == 6
    ns = {x["name"]: x["next_step"] for x in d["deals"]}
    assert ns.get("Quillstone Legal") is None and ns.get("Brightloom Textiles") is None, ns
    f = {x["stage"]: x["count"] for x in d["funnel"]}
    print("FUNNEL", d["funnel"])
    assert list(f.values())[:4] == [224, 45, 19, 10] or (f.get("leads"), f.get("won")) == (224, 10)
    assert d["stuck"]


# sources (admin)
def test_sources():
    d = requests.get(f"{API}/sources", headers=_h(), timeout=60).json()
    dis = [x for x in d["disagreements"] if x["metric"] == "leads"]
    print("DIS", dis)
    assert any(x["source"] == "Meta Ads" and x["source_total"] == 96 and x["aria_total"] == 74 for x in dis)
    assert d["metrics"]


def test_sync_now():
    r = requests.post(f"{API}/sync", headers=_h(), timeout=60)
    assert r.status_code == 200 and r.json()["ok"]


def test_export_owner():
    r = requests.get(f"{API}/export", headers=_h(), timeout=60)
    assert r.status_code == 200


# role restrictions
@pytest.mark.parametrize("acct", [("meghaagarwaljain2015@gmail.com", "DemoView2026!"), ("sarah@demo.com", "Demo1234!")])
def test_non_admin_forbidden(acct):
    h = _h(*acct)
    ctx = requests.get(f"{API}/context", headers=h, timeout=30)
    assert ctx.status_code == 200, ctx.text
    assert "sources" not in ctx.json()["tabs"]
    assert requests.get(f"{API}/sources", headers=h, timeout=30).status_code == 403
    assert requests.get(f"{API}/export", headers=h, timeout=30).status_code == 403
    assert requests.post(f"{API}/sync", headers=h, timeout=30).status_code == 403
    assert requests.get(f"{API}/today?view=b2b", headers=h, timeout=60).status_code == 200


def test_unauth():
    assert requests.get(f"{API}/today", timeout=30).status_code in (401, 403)


# CSV import preview/commit/undo
CSV = b"Deal ID,Deal Name,Stage,Amount,Won Date\nT1,Test One,Closed Won,100000,2026-12-05\nT2,Bad,Closed Won,oops,2026-12-06\n"


def test_import_roundtrip():
    h = _h()
    files = {"file": ("TEST_deals.csv", CSV, "text/csv")}
    p = requests.post(f"{API}/import/preview", headers=h, data={"kind": "deals"}, files=files, timeout=60)
    assert p.status_code == 200, p.text
    pj = p.json()
    print("PREVIEW", pj["mapping"], pj["errors"], pj["valid_rows"])
    assert pj["valid_rows"] == 1 and len(pj["errors"]) == 1
    c = requests.post(f"{API}/import/commit", headers=h, data={"kind": "deals"},
                      files={"file": ("TEST_deals.csv", CSV, "text/csv")}, timeout=60)
    assert c.status_code == 200, c.text
    cj = c.json()
    print("COMMIT", cj)
    bid = cj.get("batch_id") or cj.get("id")
    try:
        t = requests.get(f"{API}/today?view=b2b", headers=h, timeout=60).json()
        print("after import revenue", t["revenue"]["display"])
    finally:
        u = requests.post(f"{API}/import/{bid}/undo", headers=h, timeout=60)
        assert u.status_code == 200, u.text
    t = requests.get(f"{API}/today?view=b2b", headers=h, timeout=60).json()
    assert t["revenue"]["display"] == "₹48.2 L"
