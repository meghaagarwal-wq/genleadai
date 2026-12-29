import pytest
import resend

import email_switch
from deps import db


@pytest.fixture
def restore():
    doc = db["app_settings"].find_one({"key": "outbound_email"}, {"_id": 0})
    yield
    db["app_settings"].delete_many({"key": "outbound_email"})
    if doc:
        db["app_settings"].insert_one(doc)
    email_switch._cache["at"] = 0.0


def test_switch_blocks_every_resend_send_until_turned_on(restore, monkeypatch):
    email_switch.install()
    assert getattr(resend.Emails.send, "_switched", False)
    db["app_settings"].delete_many({"key": "outbound_email"})
    email_switch._cache["at"] = 0.0
    assert email_switch.is_enabled() is False  # no record = stopped
    with pytest.raises(email_switch.EmailsPausedError):
        resend.Emails.send({"to": ["x@acme.io"], "subject": "hi", "from": "a@b.co", "html": "x"})
    assert db["email_blocked_log"].find_one({"subject": "hi", "to": ["x@acme.io"]})
    email_switch.set_enabled(True, "admin@test")
    assert email_switch.is_enabled() is True
    email_switch.set_enabled(False, "admin@test")
    assert email_switch.status()["enabled"] is False
    db["email_blocked_log"].delete_many({"subject": "hi"})
