"""Demo route security: master-admin reads, signed-in + rate-limited + escaped recording email."""
import pytest
from fastapi import HTTPException

from deps import db
from routes import demo_analytics, demo_recording

USER = {"email": "ratelimit-test@example.com", "role": "owner"}


@pytest.fixture
def sent(monkeypatch):
    import resend
    out = []
    monkeypatch.setenv("RESEND_API_KEY", "test-key-not-real")
    monkeypatch.setattr(resend.Emails, "send", lambda params: out.append(params))
    db["demo_recording_send_log"].delete_many({"sender": USER["email"]})
    yield out
    db["demo_recording_send_log"].delete_many({"sender": USER["email"]})


def _req(**kw):
    return demo_recording.SendReq(**{"recording_id": "rec_test_1", "to_email": "p@example.com", **kw})


@pytest.mark.parametrize("role", ["owner", "admin", "member", "sales_rep", None])
def test_pulse_requires_master_admin(role):
    with pytest.raises(HTTPException) as e:
        demo_analytics.require_master_admin({"email": "x@example.com", "role": role})
    assert e.value.status_code == 403


def test_master_admin_allowed():
    u = {"email": "admin@demo.com", "role": "master_admin"}
    assert demo_analytics.require_master_admin(u) is u


def test_send_escapes_brand_and_message(sent):
    demo_recording.send_recording(_req(brand='<img src=x onerror="alert(1)">', message="<script>bad()</script>\nhi"),
                                  current_user=USER)
    html = sent[0]["html"]
    assert "<script>" not in html and "<img src=x" not in html
    assert "&lt;script&gt;bad()&lt;/script&gt;<br>hi" in html
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html


def test_send_subject_has_no_newlines(sent):
    demo_recording.send_recording(_req(brand="Acme\r\nBcc: evil@example.com"), current_user=USER)
    assert "\n" not in sent[0]["subject"] and "\r" not in sent[0]["subject"]


def test_send_rate_limited(sent):
    for _ in range(demo_recording.SENDS_PER_HOUR):
        demo_recording.send_recording(_req(), current_user=USER)
    with pytest.raises(HTTPException) as e:
        demo_recording.send_recording(_req(), current_user=USER)
    assert e.value.status_code == 429
    assert len(sent) == demo_recording.SENDS_PER_HOUR
