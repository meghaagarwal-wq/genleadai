"""Founder Phase 2 public API: email reports, early warnings, HubSpot (demo workspace ten_demo)."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api/founder"
TEN = "ten_demo"
_tok = {}
OWNER = ("admin@demo.com", "Demo1234!")
VIEWER = ("meghaagarwaljain2015@gmail.com", "DemoView2026!")


def _h(who=OWNER):
    if who[0] not in _tok:
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": who[0], "password": who[1]}, timeout=30)
        if r.status_code != 200:
            pytest.skip(f"login failed {who[0]}: {r.status_code}")
        _tok[who[0]] = r.json().get("token") or r.json().get("access_token")
    return {"Authorization": f"Bearer {_tok[who[0]]}", "X-Tenant-Id": TEN}


# context tabs
def test_context_tabs_owner_has_reports():
    d = requests.get(f"{API}/context", headers=_h(), timeout=30).json()
    assert "reports" in d["tabs"] and "sources" in d["tabs"]


def test_context_tabs_viewer_no_reports():
    r = requests.get(f"{API}/context", headers=_h(VIEWER), timeout=30)
    assert r.status_code == 200
    assert "reports" not in r.json()["tabs"]


# early warnings on Today
def test_today_b2b_warnings():
    d = requests.get(f"{API}/today?view=b2b", headers=_h(), timeout=60).json()
    ws = d["warnings"]
    titles = [w["title"] for w in ws]
    print(titles, [w["held"] for w in ws])
    assert any("Your tools disagree on revenue" == t for t in titles)
    assert any("short of target" in t for t in titles)
    assert any("Meta Ads is losing money" == t for t in titles)
    for w in ws:
        assert w["link"].startswith("/app/founder/")
        assert set(w) >= {"key", "kind", "severity", "title", "detail", "held", "link"}


def test_today_warnings_idempotent():
    a = requests.get(f"{API}/today?view=b2b", headers=_h(), timeout=60).json()["warnings"]
    b = requests.get(f"{API}/today?view=b2b", headers=_h(), timeout=60).json()["warnings"]
    assert [w["key"] for w in a] == [w["key"] for w in b]
    assert [w["first_seen"] for w in a] == [w["first_seen"] for w in b]


# reports
def test_reports_home():
    r = requests.get(f"{API}/reports", headers=_h(), timeout=30)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["is_demo"] is True
    assert isinstance(d["recipients"], list) and isinstance(d["sends"], list)
    assert "weekly" in d["schedule"] and d["schedule"]["timezone"]
    for rc in d["recipients"]:
        assert "confirm_token" not in rc and "unsubscribe_token" not in rc


def test_reports_viewer_forbidden():
    for path in ("/reports", "/reports/preview", "/hubspot"):
        r = requests.get(f"{API}{path}", headers=_h(VIEWER), timeout=30)
        assert r.status_code == 403, (path, r.status_code)


@pytest.mark.parametrize("aud", ["founder", "investor", "team_lead"])
@pytest.mark.parametrize("kind", ["weekly", "monthly"])
def test_preview_all(aud, kind):
    r = requests.get(f"{API}/reports/preview", params={"audience": aud, "kind": kind}, headers=_h(), timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["subject"].startswith("[Sample data]")
    assert d["snapshot"]["audience"] == aud and d["snapshot"]["kind"] == kind
    html = d["html"]
    if aud == "investor":
        for name in ("Kestrel", "Auralis", "Devika"):
            assert name not in html and name not in d["subject"]
        assert "Channels</h2>" not in html and "Waiting on you" not in html
        assert "Ad spend" not in html
    if kind == "monthly":
        assert "November 2026 closed at" in html, d["snapshot"]["headline"]
        assert "Waiting on you" not in html
    if aud == "team_lead":
        assert "Waiting on you" not in html


def test_preview_founder_weekly_has_sections():
    d = requests.get(f"{API}/reports/preview", params={"audience": "founder", "kind": "weekly"}, headers=_h(), timeout=60).json()
    assert "Waiting on you" in d["html"] and "Channels</h2>" in d["html"]
    today = requests.get(f"{API}/today?view=combined", headers=_h(), timeout=60).json()
    print("REPORT", d["snapshot"]["headline"]["title"], "| TODAY", today["headline"]["title"])


def test_preview_bad_params():
    r = requests.get(f"{API}/reports/preview", params={"audience": "x"}, headers=_h(), timeout=30)
    assert r.status_code == 400
    r = requests.get(f"{API}/reports/preview", params={"kind": "daily"}, headers=_h(), timeout=30)
    assert r.status_code == 400


def test_add_recipient_demo_409():
    r = requests.post(f"{API}/reports/recipients", json={"email": "test_x@example.com", "audience": "investor",
                                                         "frequency": "monthly"}, headers=_h(), timeout=30)
    assert r.status_code == 409, r.text
    assert "Sample data" in r.json()["detail"]


def test_add_recipient_validation():
    r = requests.post(f"{API}/reports/recipients", json={"email": "bad", "audience": "investor"}, headers=_h(), timeout=30)
    assert r.status_code == 422
    r = requests.post(f"{API}/reports/recipients", json={"email": "a@example.com", "audience": "boss"}, headers=_h(), timeout=30)
    assert r.status_code == 400


def test_send_test_demo_409():
    r = requests.post(f"{API}/reports/send-test", json={"audience": "founder", "kind": "weekly"}, headers=_h(), timeout=30)
    assert r.status_code == 409


def test_patch_delete_unknown_recipient_404():
    assert requests.patch(f"{API}/reports/recipients/rcp_nope", json={"alerts": True}, headers=_h(), timeout=30).status_code == 404
    assert requests.delete(f"{API}/reports/recipients/rcp_nope", headers=_h(), timeout=30).status_code == 404


def test_confirm_unsubscribe_bad_token():
    for p in ("confirm", "unsubscribe"):
        r = requests.get(f"{API}/reports/{p}", params={"token": "bad"}, timeout=30)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"]
        assert "Link not valid" in r.text
        r = requests.get(f"{API}/reports/{p}", params={"token": "x" * 43}, timeout=30)
        assert "Link not valid" in r.text


# hubspot
def test_hubspot_status():
    r = requests.get(f"{API}/hubspot", headers=_h(), timeout=30)
    assert r.status_code == 200 and r.json() == {"connected": False}


def test_hubspot_connect_demo_409():
    r = requests.post(f"{API}/hubspot/connect", json={"token": "pat-na1-xxxxxxxxxxxxxxxx"}, headers=_h(), timeout=30)
    assert r.status_code == 409


def test_hubspot_sync_disconnect_not_connected():
    assert requests.post(f"{API}/hubspot/sync", headers=_h(), timeout=30).status_code == 404
    assert requests.delete(f"{API}/hubspot", headers=_h(), timeout=30).status_code == 404


def test_hubspot_viewer_connect_forbidden():
    r = requests.post(f"{API}/hubspot/connect", json={"token": "pat-na1-xxxxxxxxxxxxxxxx"}, headers=_h(VIEWER), timeout=30)
    assert r.status_code == 403
