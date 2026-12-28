"""All reads/writes for the founder dashboard (fd_* collections).

Every function takes tenant_id from the caller's session; nothing here accepts
it from a request body. Swap this module to move storage to PostgreSQL.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, Optional

from pymongo import ASCENDING, UpdateOne

from deps import db

UNIQUE_KEYS = {
    "fd_ad_spend_daily": ["tenant_id", "source", "campaign", "date"],
    "fd_channel_costs": ["tenant_id", "source", "source_id"],
    "fd_deals": ["tenant_id", "source", "source_id"],
    "fd_deal_stage_history": ["tenant_id", "deal_id", "changed_at"],
    "fd_deal_activities": ["tenant_id", "source", "source_id"],
    "fd_leads": ["tenant_id", "source", "source_id"],
    "fd_transactions": ["tenant_id", "source", "source_id"],
    "fd_targets": ["tenant_id", "month", "metric"],
    "fd_fx_rates": ["tenant_id", "date", "base", "quote"],
    "fd_source_totals": ["tenant_id", "metric", "source", "period"],
    "fd_metric_definitions": ["tenant_id", "metric", "version"],
    "fd_metric_snapshots": ["tenant_id", "metric", "period", "calculated_date"],
    "fd_reconciliations": ["tenant_id", "metric", "source", "period"],
    "fd_settings": ["tenant_id"],
    "fd_decision_state": ["tenant_id", "key"],
    "fd_journey_state": ["tenant_id", "key"],
    "fd_warnings": ["tenant_id", "key", "period", "view"],
    "fd_report_recipients": ["tenant_id", "email"],
    "fd_report_sends": ["tenant_id", "recipient_id", "period_key"],
    "fd_connections": ["tenant_id", "provider"],
}
PLAIN = ["fd_sync_runs", "fd_import_batches", "fd_import_undo"]
DATA_COLLECTIONS = ["fd_ad_spend_daily", "fd_channel_costs", "fd_deals", "fd_deal_stage_history",
                    "fd_deal_activities", "fd_leads", "fd_transactions", "fd_targets", "fd_fx_rates",
                    "fd_source_totals"]
_indexed = False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_indexes() -> None:
    global _indexed
    if _indexed:
        return
    for name, keys in UNIQUE_KEYS.items():
        db[name].create_index([(k, ASCENDING) for k in keys], unique=True, name="fd_unique")
    for name in PLAIN + list(UNIQUE_KEYS):
        db[name].create_index([("tenant_id", ASCENDING)], name="fd_tenant")
    _indexed = True


def _key(name: str, doc: dict) -> dict:
    return {k: doc.get(k) for k in UNIQUE_KEYS[name]}


def upsert_many(tenant_id: str, name: str, docs: Iterable[dict], *, batch_id: Optional[str] = None) -> dict:
    """Idempotent write on the collection's unique key. Returns created/updated counts and prior docs."""
    ensure_indexes()
    created, updated, prior = 0, 0, []
    ops = []
    for d in docs:
        doc = {**d, "tenant_id": tenant_id, "synced_at": now_iso()}
        doc.setdefault("is_demo", False)
        if batch_id:
            doc["import_batch"] = batch_id
        key = _key(name, doc)
        old = db[name].find_one(key, {"_id": 0})
        if old:
            updated += 1
            prior.append(old)
        else:
            created += 1
        ops.append(UpdateOne(key, {"$set": doc}, upsert=True))
    if ops:
        db[name].bulk_write(ops, ordered=False)
    return {"created": created, "updated": updated, "prior": prior}


def find(tenant_id: str, name: str, query: Optional[dict] = None, *, sort=None, limit: int = 0) -> list:
    q = {**(query or {}), "tenant_id": tenant_id}
    cur = db[name].find(q, {"_id": 0})
    if sort:
        cur = cur.sort(sort)
    if limit:
        cur = cur.limit(limit)
    return list(cur)


def find_one(tenant_id: str, name: str, query: Optional[dict] = None, *, sort=None) -> Optional[dict]:
    rows = find(tenant_id, name, query, sort=sort, limit=1)
    return rows[0] if rows else None


def insert(tenant_id: str, name: str, doc: dict) -> dict:
    doc = {**doc, "tenant_id": tenant_id}
    db[name].insert_one(dict(doc))
    doc.pop("_id", None)
    return doc


def update(tenant_id: str, name: str, query: dict, patch: dict, *, upsert: bool = False) -> int:
    r = db[name].update_one({**query, "tenant_id": tenant_id}, {"$set": patch}, upsert=upsert)
    return r.modified_count + (1 if r.upserted_id else 0)


def update_many(tenant_id: str, name: str, query: dict, patch: dict) -> int:
    return db[name].update_many({**query, "tenant_id": tenant_id}, {"$set": patch}).modified_count


def delete(tenant_id: str, name: str, query: dict) -> int:
    return db[name].delete_many({**query, "tenant_id": tenant_id}).deleted_count


def claim(tenant_id: str, name: str, key: dict, patch: dict, lease_minutes: int = 30) -> bool:
    """Atomic once-only claim on a unique key: False if already sent or in progress (an abandoned claim expires)."""
    from datetime import timedelta
    from pymongo.errors import DuplicateKeyError
    ensure_indexes()
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=lease_minutes)).isoformat()
    try:
        db[name].update_one({**key, "tenant_id": tenant_id, "$or": [{"status": {"$nin": ["sent", "sending"]}},
                                                                    {"status": "sending", "started_at": {"$lt": cutoff}}]},
                            {"$set": patch, "$inc": {"attempts": 1}}, upsert=True)
        return True
    except DuplicateKeyError:
        return False


def find_all_tenants(name: str, query: dict) -> list:
    """Background jobs only: rows across workspaces, each still carrying its own tenant_id."""
    return list(db[name].find(query, {"_id": 0}))


def find_by_token(name: str, field: str, token: str) -> Optional[dict]:
    """Public confirm/unsubscribe links: the random token is the only key."""
    if not token or len(token) < 20:
        return None
    return db[name].find_one({field: token}, {"_id": 0})


def delete_batch(tenant_id: str, name: str, batch_id: str) -> int:
    """Undo of one import batch, triggered only by the owner/admin undo action."""
    return db[name].delete_many({"tenant_id": tenant_id, "import_batch": batch_id}).deleted_count


def restore(tenant_id: str, name: str, docs: list) -> None:
    for d in docs:
        d = {**d, "tenant_id": tenant_id}
        db[name].replace_one(_key(name, d), d, upsert=True)


# ── settings ────────────────────────────────────────────────────────
DEFAULT_TZ = "Asia/Kolkata"


def get_settings(tenant_id: str) -> dict:
    s = find_one(tenant_id, "fd_settings") or {}
    return {
        "enabled": bool(s.get("enabled")),
        "timezone": s.get("timezone") or DEFAULT_TZ,
        "timezone_confirmed": bool(s.get("timezone_confirmed")),
        "mismatch_threshold_pct": float(s.get("mismatch_threshold_pct") or 1.0),
        "reporting_currency": s.get("reporting_currency"),
        "scalable_channels": s.get("scalable_channels") or [],
    }


def save_settings(tenant_id: str, patch: dict) -> dict:
    update(tenant_id, "fd_settings", {}, {**patch, "updated_at": now_iso()}, upsert=True)
    return get_settings(tenant_id)


def export_all(tenant_id: str) -> dict:
    return {name: find(tenant_id, name) for name in DATA_COLLECTIONS + ["fd_metric_definitions",
                                                                        "fd_metric_snapshots", "fd_sync_runs",
                                                                        "fd_reconciliations", "fd_settings"]}
