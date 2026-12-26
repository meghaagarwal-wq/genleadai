"""Consent, channel and attribution fixes (after the user's per-channel consent patch)."""
import asyncio
import uuid

import pytest
from starlette.requests import Request

from deps import db
from routes import outreach
from routes.compliance import can_send_email
from routes.lead_capture import CapturePayload, capture_lead, consent_held
from services.lead_channels import normalize_channel

TENANT = f"ten_test_consent_{uuid.uuid4().hex[:6]}"


def _req(internal=False, ip="203.0.113.7"):
    r = Request({"type": "http", "method": "POST", "path": "/", "headers": [(b"x-forwarded-for", ip.encode())],
                 "query_string": b""})
    if internal:
        r.state.internal_capture = True
    return r


def _capture(internal=False, **kw):
    base = {"tenant_id": TENANT, "first_name": "Asha", "email": "asha@example.com", "phone": "+91 98765 43210"}
    return asyncio.run(capture_lead(CapturePayload(**{**base, **kw}), _req(internal)))


@pytest.fixture(autouse=True, scope="module")
def _tenant():
    db["tenants"].insert_one({"id": TENANT, "name": "Consent test"})
    yield
    for col in ("tenants", "leads", "outreach_touchpoints", "outreach_campaigns", "contact_campaign_status",
                "outreach_campaign_logs"):
        db[col].delete_many({"$or": [{"id": TENANT}, {"tenant_id": TENANT}]})


# ── Fix 1: email gate ────────────────────────────────────────────────
@pytest.mark.parametrize("lead,allow,reason", [
    ({"opted_in": False}, True, "ok"),                                   # B2B: opted_in not required
    ({}, True, "ok"),                                                     # older lead, no flags
    ({"opted_out": True}, False, "opted_out"),
    ({"consent_email": False}, False, "no_email_consent"),
    ({"consent_email": False, "opted_in_source": "replied_first"}, True, "ok"),
    ({"consent_email": True, "opted_in": True}, True, "ok"),
])
def test_can_send_email(lead, allow, reason):
    assert can_send_email(lead) == {"allow": allow, "reason": reason}


def _campaign_with_two_steps(lead_id):
    cid = f"oc_{uuid.uuid4().hex[:8]}"
    db["outreach_campaigns"].insert_one({"id": cid, "tenant_id": TENANT, "name": "t"})
    for n, ch in ((1, "email"), (2, "linkedin")):
        db["outreach_touchpoints"].insert_one({"id": f"ot_{cid}_{n}", "tenant_id": TENANT, "campaign_id": cid,
                                               "step_number": n, "channel": ch, "message_template": "Hi",
                                               "delay_hours": 0})
    row = {"id": f"ccs_{cid}", "tenant_id": TENANT, "campaign_id": cid, "contact_id": lead_id,
           "current_step": 1, "status": "active", "tags": [], "next_due_at": "2000-01-01T00:00:00+00:00"}
    db["contact_campaign_status"].insert_one(dict(row))
    return row


def test_email_step_skipped_not_unsubscribed():
    lid = f"lead_{uuid.uuid4().hex[:6]}"
    db["leads"].insert_one({"id": lid, "tenant_id": TENANT, "email": "x@example.com", "consent_email": False})
    row = _campaign_with_two_steps(lid)
    res = asyncio.run(outreach._send_one(row))
    assert res["error"] == "skipped:no_email_consent"
    after = db["contact_campaign_status"].find_one({"id": row["id"]})
    assert after["status"] == "active" and after["current_step"] == 2
    log = db["outreach_campaign_logs"].find_one({"contact_id": lid, "action": "skipped"})
    assert log["skip_reason"] == "no_email_consent" and log["step_number"] == 1


def test_email_opted_out_lead_skipped():
    lid = f"lead_{uuid.uuid4().hex[:6]}"
    db["leads"].insert_one({"id": lid, "tenant_id": TENANT, "email": "y@example.com", "opted_out": True})
    row = _campaign_with_two_steps(lid)
    assert asyncio.run(outreach._send_one(row))["error"] == "skipped:opted_out"
    assert db["contact_campaign_status"].find_one({"id": row["id"]})["status"] == "active"


# ── Fix 3: channel names ─────────────────────────────────────────────
@pytest.mark.parametrize("kw,channel", [
    ({"utm_source": "fb", "utm_medium": "cpc"}, "meta_paid"),
    ({"utm_source": "Facebook", "utm_medium": "paid_social"}, "meta_paid"),
    ({"utm_source": "ig", "utm_medium": "social"}, "meta_organic"),
    ({"utm_source": "instagram"}, "meta_unknown"),
    ({"utm_source": "meta", "utm_medium": "weird"}, "meta_unknown"),
    ({"fbclid": "abc"}, "meta_unknown"),                      # fbclid is on organic links too
    ({"gclid": "xyz"}, "google_paid"),
    ({"utm_source": "google", "utm_medium": "cpc"}, "google_paid"),
    ({"utm_source": "google", "utm_medium": "organic"}, "google_organic"),
    ({"referrer": "https://www.google.co.in/"}, "google_organic"),
    ({"utm_source": "linkedin", "utm_medium": "paid"}, "linkedin_paid"),
    ({"utm_source": "newsletter"}, "email_organic"),
    ({"utm_source": "google_ads"}, "google_paid"),
    ({"utm_source": "meta_ads", "utm_medium": "organic"}, "meta_organic"),   # explicit medium wins
    ({"utm_source": "partner-site-42"}, "unknown"),           # never guess
    ({"referrer": "https://some-blog.example/post"}, "unknown"),
    ({}, "unknown"),
])
def test_normalize_channel(kw, channel):
    assert normalize_channel(**kw)["channel"] == channel


def test_capture_keeps_raw_source_and_normalises():
    _capture(email="raw@example.com", phone="+91 90000 00001", consent=True, utm_source="FB", utm_medium="cpc")
    lead = db["leads"].find_one({"tenant_id": TENANT, "email": "raw@example.com"})
    assert lead["utm_source"] == "FB"
    assert lead["source_channel"] == "meta_paid" and lead["channel"]["paid"] is True


def test_capture_unknown_source_keeps_legacy_channel():
    _capture(email="unk@example.com", phone="+91 90000 00002", consent=True, utm_source="partner-site")
    lead = db["leads"].find_one({"tenant_id": TENANT, "email": "unk@example.com"})
    assert lead["source_channel"] == "website_widget" and lead["channel"]["channel"] == "unknown"


# ── Fixes 4 + 5: append-only history ─────────────────────────────────
def test_consent_and_attribution_history_append_only():
    em, ph = "hist@example.com", "+91 90000 00003"
    _capture(email=em, phone=ph, consent_whatsapp=True, consent_text="WA ok", landing_page="/a",
             utm_source="google", utm_medium="cpc", gclid="G1")
    _capture(email=em, phone=ph, consent_email=True, consent_text="Email ok", landing_page="/b",
             utm_source="ig", utm_medium="social", fbclid="F1")
    lead = db["leads"].find_one({"tenant_id": TENANT, "email": em})
    hist = lead["consent_history"]
    assert [h["text"] for h in hist] == ["WA ok", "Email ok"]
    assert hist[0]["whatsapp"] is True and hist[0]["email"] is False and hist[0]["ip"] == "203.0.113.7"
    assert hist[1]["landing_page"] == "/b" and hist[1]["at"]
    assert lead["consent"]["text"] == "WA ok"                      # first record not overwritten
    assert lead["consent_whatsapp"] is True and lead["consent_email"] is True
    att = lead["attribution_history"]
    assert [a.get("gclid") or a.get("fbclid") for a in att] == ["G1", "F1"]
    assert lead["attribution"]["gclid"] == "G1"                    # first touch kept
    assert att[1]["channel"] == "meta_organic" and att[1]["captured_at"]


def test_repeat_without_tags_adds_no_attribution_row():
    em, ph = "notags@example.com", "+91 90000 00004"
    _capture(email=em, phone=ph, consent=True, utm_source="google", utm_medium="cpc")
    _capture(email=em, phone=ph, consent=True)
    lead = db["leads"].find_one({"tenant_id": TENANT, "email": em})
    assert len(lead["attribution_history"]) == 1 and len(lead["consent_history"]) == 2


# ── Fix 6: webhook leads held for missing consent ────────────────────
def test_webhook_without_consent_is_held_and_counted():
    _capture(internal=True, email="hook1@example.com", phone="+91 90000 00005", source_detail="zapier")
    _capture(internal=True, email="hook2@example.com", phone="+91 90000 00006", source_detail="zapier")
    _capture(internal=True, email="hook3@example.com", phone="+91 90000 00007", source_detail="meta_lead_ads")
    _capture(internal=True, email="hook4@example.com", phone="+91 90000 00008", source_detail="zapier", consent=True)
    lead = db["leads"].find_one({"tenant_id": TENANT, "email": "hook1@example.com"})
    assert lead["opted_in"] is False and lead["consent_email"] is False
    assert lead["consent_status"] == "held_missing_consent"
    out = asyncio.run(consent_held({"id": TENANT}))
    assert out == {"total": 3, "by_source": [{"source": "zapier", "count": 2}, {"source": "meta_lead_ads", "count": 1}]}


def test_public_form_without_consent_still_rejected():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as e:
        _capture(email="noconsent@example.com", phone="+91 90000 00009")
    assert e.value.status_code == 400


# ── Fix 2: campaign email send path (provider mocked; nothing real is sent) ──
@pytest.fixture
def mock_provider(monkeypatch):
    import email_delivery
    sent = []

    def fake(**kw):
        sent.append(kw)
        return email_delivery.DeliveryResult(delivered=True, delivery_status=fake.status)
    fake.status = "sent"
    monkeypatch.setattr(email_delivery, "send_email_safe", fake)
    monkeypatch.setattr(email_delivery.resend.Emails, "send", lambda *a, **k: pytest.fail("real send attempted"))
    return fake, sent


def _email_lead(**extra):
    lid = f"lead_{uuid.uuid4().hex[:6]}"
    db["leads"].insert_one({"id": lid, "tenant_id": TENANT, "email": f"{lid}@example.com", **extra})
    return lid


def test_campaign_email_sends_through_send_email_safe(mock_provider):
    fake, sent = mock_provider
    lid = _email_lead(first_name="Ravi")
    row = _campaign_with_two_steps(lid)
    res = asyncio.run(outreach._send_one(row))
    assert res == {"ok": True, "sent": True, "step": 1}
    assert sent[0]["to_email"] == f"{lid}@example.com" and sent[0]["purpose"] == "outreach_campaign"
    assert set(sent[0]) == {"to_email", "subject", "html", "purpose"}


def test_campaign_email_html_is_escaped(mock_provider):
    fake, sent = mock_provider
    lid = _email_lead()
    row = _campaign_with_two_steps(lid)
    db["outreach_touchpoints"].update_one({"campaign_id": row["campaign_id"], "step_number": 1},
                                          {"$set": {"message_template": "<script>x</script>\nBye"}})
    asyncio.run(outreach._send_one(row))
    assert sent[0]["html"] == "&lt;script&gt;x&lt;/script&gt;<br>Bye"


def test_legacy_failed_rows_are_held_not_sent(mock_provider):
    fake, sent = mock_provider
    lid = _email_lead()
    row = _campaign_with_two_steps(lid)
    row["last_error"] = outreach.LEGACY_EMAIL_IMPORT_ERROR
    db["contact_campaign_status"].update_one({"id": row["id"]}, {"$set": {"last_error": row["last_error"]}})
    assert asyncio.run(outreach._send_one(row))["error"] == "held:email_backlog"
    assert sent == []
    assert db["contact_campaign_status"].find_one({"id": row["id"]})["status"] == "held_email_backlog"
    out = asyncio.run(outreach.email_backlog({"id": TENANT}))
    assert row["id"] in [r["id"] for r in out["rows"]]


def test_test_mode_forward_is_held_not_repeated(mock_provider):
    fake, sent = mock_provider
    fake.status = "test_mode_forwarded"
    lid = _email_lead()
    row = _campaign_with_two_steps(lid)
    res = asyncio.run(outreach._send_one(row))
    assert res["ok"] is False and len(sent) == 1
    assert db["contact_campaign_status"].find_one({"id": row["id"]})["status"] == "held_email_backlog"
