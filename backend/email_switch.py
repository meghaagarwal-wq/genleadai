"""App-wide outbound email switch. Every Resend send in the app goes through resend.Emails.send,
so the switch wraps that one call. No switch record = emails stopped."""
import logging
import time
from datetime import datetime, timezone

import resend

from deps import db

logger = logging.getLogger(__name__)
_col = db["app_settings"]
_blocked = db["email_blocked_log"]
_KEY = "outbound_email"
_cache = {"at": 0.0, "on": False}


class EmailsPausedError(RuntimeError):
    pass


def is_enabled() -> bool:
    if time.monotonic() - _cache["at"] > 10:
        doc = _col.find_one({"key": _KEY}, {"_id": 0})
        _cache.update(at=time.monotonic(), on=bool(doc and doc.get("enabled")))
    return _cache["on"]


def set_enabled(enabled: bool, by: str) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    _col.update_one({"key": _KEY}, {"$set": {"key": _KEY, "enabled": enabled, "changed_by": by, "changed_at": now}},
                    upsert=True)
    _cache["at"] = 0.0
    return status()


def status() -> dict:
    doc = _col.find_one({"key": _KEY}, {"_id": 0}) or {}
    return {"enabled": bool(doc.get("enabled")), "changed_by": doc.get("changed_by"), "changed_at": doc.get("changed_at"),
            "blocked_since_change": _blocked.count_documents({"at": {"$gte": doc.get("changed_at") or ""}}),
            "recent_blocked": list(_blocked.find({}, {"_id": 0}).sort("at", -1).limit(20))}


def install() -> None:
    if getattr(resend.Emails.send, "_switched", False):
        return
    original = resend.Emails.send

    def guarded(params, *a, **kw):
        if not is_enabled():
            to = params.get("to") if isinstance(params, dict) else None
            _blocked.insert_one({"at": datetime.now(timezone.utc).isoformat(), "to": to if isinstance(to, list) else [to],
                                 "subject": (params.get("subject") if isinstance(params, dict) else None)})
            logger.warning("[email_switch] blocked outbound email (emails are switched off)")
            raise EmailsPausedError("Outgoing emails are switched off by the admin.")
        return original(params, *a, **kw)

    guarded._switched = True
    resend.Emails.send = guarded
