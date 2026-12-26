import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
BANNED = ["skincare", "serum", "coffee", "cortex", "lumen", "northwind", "glow"]


@pytest.fixture(scope="module")
def s():
    return requests.Session()


# Enrich: cached spatiotech profile is B2B and on-topic
def test_enrich_spatiotech(s):
    r = s.get(f"{BASE_URL}/api/enrich", params={"domain": "spatiotech.ai"}, timeout=60)
    assert r.status_code == 200
    d = r.json()
    p = d["profile"]
    assert p["business_model"] == "b2b"
    assert len(p["contacts"]) >= 6
    assert 1 <= p["cycle_days"] <= 365
    txt = str(p).lower()
    for w in BANNED:
        assert w not in txt, w


@pytest.mark.parametrize("dom,mode", [("allbirds.com", "b2c"), ("thoughtbot.com", "b2b")])
def test_enrich_modes(s, dom, mode):
    r = s.get(f"{BASE_URL}/api/enrich", params={"domain": dom}, timeout=60)
    assert r.status_code == 200
    assert r.json()["profile"]["business_model"] == mode


# Unknown domain -> generic profile, not other company's samples
def test_enrich_nonexistent(s):
    r = s.get(f"{BASE_URL}/api/enrich", params={"domain": "nonexistent-zzqq-company.com"}, timeout=60)
    assert r.status_code == 200
    p = r.json()["profile"]
    txt = str(p).lower()
    for w in BANNED:
        assert w not in txt, w
    # iter179 fix — unreachable site -> deterministic generic profile, no logo
    d = r.json()
    assert p["source"] == "generic"
    assert d.get("logoUrl") is None
    r2 = s.get(f"{BASE_URL}/api/enrich", params={"domain": "nonexistent-zzqq-company.com"}, timeout=60)
    assert r2.json()["profile"] == p


# Share-your-profile save + fetch round trip
def test_profile_edit_roundtrip(s):
    base = s.get(f"{BASE_URL}/api/enrich", params={"domain": "spatiotech.ai"}, timeout=60).json()["profile"]
    prof = dict(base)
    prof["products"] = [dict(x) for x in base["products"]]
    prof["products"][0]["name"] = "TEST_SafetySim Pro"
    prof["contacts"] = [dict(x) for x in base["contacts"]]
    prof["contacts"][0]["name"] = "Zara Quinn"
    r = s.post(f"{BASE_URL}/api/enrich/profile", json={"domain": "spatiotech.ai", "profile": prof})
    assert r.status_code == 200, r.text
    d = r.json()
    assert isinstance(d["id"], str) and d["id"]
    assert d["profile"]["products"][0]["name"] == "TEST_SafetySim Pro"
    assert d["profile"]["contacts"][0]["name"] == "Zara Quinn"
    assert d["profile"]["source"] == "edited"
    g = s.get(f"{BASE_URL}/api/enrich/profile/{d['id']}")
    assert g.status_code == 200
    gd = g.json()
    assert gd["domain"] == "spatiotech.ai"
    assert gd["profile"]["products"][0]["name"] == "TEST_SafetySim Pro"
    assert "_id" not in gd


def test_profile_edit_unknown_404(s):
    r = s.get(f"{BASE_URL}/api/enrich/profile/doesnotexist123")
    assert r.status_code == 404


def test_profile_edit_invalid_domain(s):
    r = s.post(f"{BASE_URL}/api/enrich/profile", json={"domain": "!!!", "profile": {}})
    assert r.status_code in (400, 422)


def test_profile_edit_too_large(s):
    r = s.post(f"{BASE_URL}/api/enrich/profile", json={"domain": "spatiotech.ai", "profile": {"summary": "x" * 25000}})
    assert r.status_code == 413


# Sanitize clamps garbage values
def test_profile_edit_sanitizes(s):
    r = s.post(f"{BASE_URL}/api/enrich/profile", json={"domain": "spatiotech.ai",
               "profile": {"name": "TEST_Co", "business_model": "weird", "cycle_days": 99999, "acv": -5,
                           "products": "notalist", "contacts": None}})
    assert r.status_code == 200, r.text
    p = r.json()["profile"]
    assert p["business_model"] in ("b2b", "b2c", "hybrid")
    assert 1 <= p["cycle_days"] <= 365
    assert p["acv"] >= 10
    assert len(p["products"]) >= 1 and len(p["contacts"]) >= 6


# ── Claude move: failure and bad output fall back exactly as before ──
def test_build_profile_falls_back_when_claude_fails(monkeypatch):
    from routes import demo_profile

    async def boom(**kw):
        raise RuntimeError("claude down")
    monkeypatch.setattr(demo_profile, "claude_call", boom)
    assert demo_profile.build_profile("Acme", "acme.com", None, None, None) is None


def test_build_profile_rejects_non_object(monkeypatch):
    from routes import demo_profile

    async def as_list(**kw):
        return ["not", "a", "profile"]
    monkeypatch.setattr(demo_profile, "claude_call", as_list)
    assert demo_profile.build_profile("Acme", "acme.com", None, None, None) is None


def test_build_profile_uses_claude_wrapper(monkeypatch):
    from routes import demo_profile
    seen = {}

    async def fake(**kw):
        seen.update(kw)
        return {"business_model": "b2c", "name": "Acme", "products": [{"name": "Widget", "price": 20}]}
    monkeypatch.setattr(demo_profile, "claude_call", fake)
    p = demo_profile.build_profile("Acme", "acme.com", "t", "d", "body")
    assert seen["task_type"] == demo_profile.TaskType.DEMO_PROFILE and seen["response_format"] == "json"
    assert p["source"] == "llm" and p["business_model"] == "b2c" and p["version"] == demo_profile.PROFILE_VERSION
