"""CSV import for every 1A data type: mapping, preview, row-level errors, undo by batch."""
from __future__ import annotations

import csv
import hashlib
import io
import uuid
from datetime import datetime
from typing import Optional

from services.metrics import calc
from services.metrics import repository as repo
from services.metrics.money import to_minor

# field: (required, kind, aliases)
TYPES = {
    "ad_spend": ("fd_ad_spend_daily", {
        "date": (True, "date", ["day", "date"]), "channel": (True, "channel", ["channel", "platform", "source"]),
        "campaign": (False, "text", ["campaign", "campaign name"]), "spend": (True, "money", ["spend", "cost", "amount"]),
        "currency": (False, "currency", ["currency"]), "clicks": (False, "int", ["clicks"]),
        "conversions": (False, "int", ["conversions", "results", "leads"]), "segment": (False, "text", ["segment"])}),
    "channel_costs": ("fd_channel_costs", {
        "date": (True, "date", ["date", "month"]), "channel": (True, "channel", ["channel"]),
        "amount": (True, "money", ["amount", "cost", "spend"]), "currency": (False, "currency", ["currency"]),
        "note": (False, "text", ["note", "description"])}),
    "deals": ("fd_deals", {
        "id": (True, "text", ["id", "deal id", "record id"]), "name": (True, "text", ["name", "deal", "deal name"]),
        "company": (False, "text", ["company", "account"]), "stage": (True, "text", ["stage", "deal stage"]),
        "status": (False, "status", ["status"]), "value": (True, "money", ["value", "amount", "deal value"]),
        "currency": (False, "currency", ["currency"]), "probability": (False, "prob", ["probability", "chance"]),
        "expected_close": (False, "date", ["expected close", "close date", "expected"]),
        "owner": (False, "text", ["owner", "deal owner"]), "won_date": (False, "date", ["won date", "closed won date"]),
        "contact_email": (False, "text", ["email", "contact email"]), "contact_phone": (False, "text", ["phone", "contact phone"]),
        "channel": (False, "channel", ["channel", "source", "lead source"]),
        "deal_type": (False, "text", ["type", "deal type"]), "signed_agreement": (False, "bool", ["signed", "signed agreement"]),
        "next_step": (False, "text", ["next step"]), "contact_name": (False, "text", ["contact", "contact name"]),
        "segment": (False, "text", ["segment"])}),
    "stage_history": ("fd_deal_stage_history", {
        "deal_id": (True, "text", ["deal id", "deal"]), "old_stage": (False, "text", ["old stage", "from"]),
        "new_stage": (True, "text", ["new stage", "to", "stage"]), "changed_at": (True, "date", ["changed at", "date"])}),
    "activities": ("fd_deal_activities", {
        "id": (False, "text", ["id"]), "deal_id": (True, "text", ["deal id", "deal"]),
        "type": (True, "text", ["type", "activity"]), "date": (True, "date", ["date"]),
        "direction": (False, "text", ["direction"]), "note": (False, "text", ["note"])}),
    "leads": ("fd_leads", {
        "id": (False, "text", ["id", "lead id"]), "email": (False, "text", ["email"]), "phone": (False, "text", ["phone", "mobile"]),
        "name": (False, "text", ["name", "full name"]), "company": (False, "text", ["company"]),
        "created": (True, "date", ["created", "created at", "date"]), "channel": (False, "channel", ["channel", "source"]),
        "utm_medium": (False, "text", ["utm_medium", "medium"]), "qualified": (False, "bool", ["qualified"]),
        "disqualify_reason": (False, "text", ["disqualify reason", "not qualified because"])}),
    "orders": ("fd_transactions", {
        "id": (True, "text", ["id", "order id"]), "kind": (False, "text", ["kind", "type"]),
        "status": (True, "text", ["status", "payment status"]), "amount": (True, "money", ["amount", "total"]),
        "currency": (False, "currency", ["currency"]), "date": (True, "date", ["date", "created at"]),
        "customer_email": (False, "text", ["email", "customer email"]), "customer_phone": (False, "text", ["phone"]),
        "channel": (False, "channel", ["channel", "source"])}),
    "targets": ("fd_targets", {
        "month": (True, "month", ["month"]), "amount": (True, "money", ["amount", "target"]),
        "currency": (False, "currency", ["currency"]), "metric": (False, "text", ["metric"])}),
    "fx_rates": ("fd_fx_rates", {
        "date": (True, "date", ["date"]), "base": (True, "currency", ["base", "from"]),
        "quote": (True, "currency", ["quote", "to"]), "rate": (True, "float", ["rate"])}),
    "source_totals": ("fd_source_totals", {
        "metric": (True, "text", ["metric"]), "source": (True, "text", ["source", "tool"]),
        "period": (True, "month", ["period", "month"]), "amount": (False, "money", ["amount", "total"]),
        "count": (False, "int", ["count"]), "reason": (False, "text", ["reason", "note"]),
        "segment": (False, "text", ["segment"])}),
}
DATE_FORMATS = {"YYYY-MM-DD": "%Y-%m-%d", "DD/MM/YYYY": "%d/%m/%Y", "MM/DD/YYYY": "%m/%d/%Y", "DD-MM-YYYY": "%d-%m-%Y"}
WON = {"won", "closed won", "closedwon"}
LOST = {"lost", "closed lost", "closedlost"}


def read_csv(content: bytes) -> tuple:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    return [h.strip() for h in (reader.fieldnames or [])], [dict(r) for r in reader]


def suggest_mapping(kind: str, headers: list) -> dict:
    fields = TYPES[kind][1]
    lower = {h.lower().strip(): h for h in headers}
    return {f: next((lower[a] for a in spec[2] if a in lower), None) for f, spec in fields.items()}


def _parse(kind: str, raw: str, date_fmt: str, default_currency: str):
    v = (raw or "").strip()
    if kind in ("text", "status"):
        return v or None
    if not v:
        return None
    if kind == "money":
        m = to_minor(v)
        if m is None:
            raise ValueError(f"'{v}' is not an amount")
        return m
    if kind == "date":
        try:
            return datetime.strptime(v[:10], DATE_FORMATS[date_fmt]).date().isoformat()
        except ValueError:
            raise ValueError(f"'{v}' is not a date in {date_fmt}")
    if kind == "month":
        try:
            return datetime.strptime(v[:7], "%Y-%m").strftime("%Y-%m")
        except ValueError:
            raise ValueError(f"'{v}' is not a month like 2026-12")
    if kind == "int":
        return int(float(v.replace(",", "")))
    if kind == "float":
        return float(v)
    if kind == "prob":
        x = float(v.rstrip("%"))
        x = x / 100 if x > 1 else x
        if not 0 <= x <= 1:
            raise ValueError(f"'{v}' is not a probability")
        return x
    if kind == "bool":
        return v.lower() in ("yes", "true", "1", "y")
    if kind == "currency":
        if len(v) != 3 or not v.isalpha():
            raise ValueError(f"'{v}' is not a 3-letter currency code")
        return v.upper()
    if kind == "channel":
        return v
    raise ValueError(kind)


def _sid(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


def to_record(kind: str, row: dict, currency: str) -> dict:
    src = f"csv:{kind}"
    cur = row.get("currency") or currency
    if kind == "ad_spend":
        ch = calc.founder_channel(row["channel"], "cpc")
        return {"source": src, "date": row["date"], "channel": ch, "campaign": f"{ch}|{row.get('campaign') or '-'}",
                "spend_minor": row["spend"], "currency": cur, "clicks": row.get("clicks"),
                "platform_conversions": row.get("conversions"), "segment": (row.get("segment") or "b2b").lower(), "source_id": _sid(row["date"], ch, row.get("campaign"))}
    if kind == "channel_costs":
        ch = calc.founder_channel(row["channel"])
        return {"source": src, "source_id": _sid(row["date"], ch, row.get("note")), "date": row["date"], "channel": ch,
                "amount_minor": row["amount"], "currency": cur, "note": row.get("note")}
    if kind == "deals":
        stage = row["stage"]
        status = (row.get("status") or "").lower() or ("won" if stage.lower() in WON else "lost" if stage.lower() in LOST else "open")
        if status == "won" and not row.get("won_date"):
            raise ValueError("won deal has no won date")
        prob = row.get("probability")
        return {"source": src, "source_id": row["id"], "name": row["name"], "company": row.get("company"), "stage": stage,
                "status": status, "value_minor": row["value"], "currency": cur,
                "probability": 1.0 if status == "won" else 0.0 if status == "lost" else (prob if prob is not None else 0.0),
                "probability_given": prob is not None or status != "open", "expected_close": row.get("expected_close"),
                "owner": row.get("owner"), "won_date": row.get("won_date") if status == "won" else None,
                "lead_email": row.get("contact_email"), "lead_phone": row.get("contact_phone"),
                "channel": calc.founder_channel(row["channel"]) if row.get("channel") else None,
                "deal_type": (row.get("deal_type") or "new").lower(), "signed_agreement": row.get("signed_agreement"),
                "next_step": row.get("next_step"), "contact_name": row.get("contact_name"),
                "segment": "b2c" if (row.get("segment") or "").lower() == "b2c" else "b2b"}
    if kind == "stage_history":
        return {"source": src, "deal_id": row["deal_id"], "old_stage": row.get("old_stage"),
                "new_stage": row["new_stage"].lower(), "changed_date": row["changed_at"], "changed_at": row["changed_at"]}
    if kind == "activities":
        return {"source": src, "source_id": row.get("id") or _sid(row["deal_id"], row["type"], row["date"]),
                "deal_id": row["deal_id"], "type": row["type"].lower(), "date": row["date"],
                "direction": row.get("direction"), "note": row.get("note")}
    if kind == "leads":
        if not (row.get("email") or row.get("phone")):
            raise ValueError("needs an email or a phone")
        return {"source": src, "source_id": row.get("id") or _sid(row.get("email"), row.get("phone"), row["created"]),
                "email": row.get("email"), "phone": row.get("phone"), "name": row.get("name"), "company": row.get("company"),
                "created_date": row["created"], "channel": calc.founder_channel(row.get("channel"), row.get("utm_medium")),
                "qualified": row.get("qualified"), "disqualify_reason": row.get("disqualify_reason")}
    if kind == "orders":
        k = (row.get("kind") or "order").lower()
        if k not in ("order", "refund"):
            raise ValueError("kind must be order or refund")
        return {"source": src, "source_id": row["id"], "kind": k, "status": row["status"].lower(),
                "amount_minor": row["amount"], "currency": cur, "date": row["date"],
                "customer_email": row.get("customer_email"), "customer_phone": row.get("customer_phone"),
                "channel": calc.founder_channel(row["channel"]) if row.get("channel") else None}
    if kind == "targets":
        return {"source": src, "month": row["month"], "metric": (row.get("metric") or "revenue").lower(),
                "amount_minor": row["amount"], "currency": cur}
    if kind == "fx_rates":
        if row["rate"] <= 0:
            raise ValueError("rate must be above zero")
        return {"source": src, "date": row["date"], "base": row["base"], "quote": row["quote"], "rate": row["rate"]}
    if kind == "source_totals":
        if row.get("amount") is None and row.get("count") is None:
            raise ValueError("needs an amount or a count")
        return {"source": row["source"], "metric": row["metric"].lower(), "period": row["period"],
                "amount_minor": row.get("amount"), "count": row.get("count"), "reason": row.get("reason"),
                "segment": (row.get("segment") or "").lower() or None}
    raise ValueError(kind)


def parse(kind: str, content: bytes, mapping: Optional[dict], date_fmt: str, currency: str) -> dict:
    if kind not in TYPES:
        raise ValueError(f"unknown import type {kind}")
    if date_fmt not in DATE_FORMATS:
        raise ValueError(f"unknown date format {date_fmt}")
    headers, rows = read_csv(content)
    fields = TYPES[kind][1]
    mapping = mapping or suggest_mapping(kind, headers)
    missing = [f for f, spec in fields.items() if spec[0] and not mapping.get(f)]
    good, errors = [], []
    if not missing:
        for i, raw in enumerate(rows, start=2):
            try:
                vals = {}
                for f, (req, kind_, _) in fields.items():
                    col = mapping.get(f)
                    v = _parse(kind_, raw.get(col, "") if col else "", date_fmt, currency)
                    if req and v is None:
                        raise ValueError(f"'{col}' is empty")
                    vals[f] = v
                good.append(to_record(kind, vals, currency))
            except (ValueError, KeyError) as e:
                errors.append({"row": i, "error": str(e)})
    return {"headers": headers, "mapping": mapping, "missing_fields": missing, "rows": good, "errors": errors,
            "row_count": len(rows)}


def commit(tenant_id: str, kind: str, parsed: dict, user_email: str, filename: str) -> dict:
    coll = TYPES[kind][0]
    batch_id = f"imp_{uuid.uuid4().hex[:10]}"
    res = repo.upsert_many(tenant_id, coll, parsed["rows"], batch_id=batch_id)
    if res["prior"]:
        repo.insert(tenant_id, "fd_import_undo", {"batch_id": batch_id, "collection": coll, "prior": res["prior"]})
    batch = {"id": batch_id, "type": kind, "collection": coll, "filename": filename, "created": res["created"],
             "updated": res["updated"], "errors": len(parsed["errors"]), "by": user_email, "at": repo.now_iso(),
             "status": "active"}
    repo.insert(tenant_id, "fd_import_batches", batch)
    repo.insert(tenant_id, "fd_sync_runs", {"id": batch_id, "source": f"CSV: {kind.replace('_', ' ')}", "kind": "csv",
                                           "started": batch["at"], "finished": repo.now_iso(),
                                           "records_read": len(parsed["rows"]), "result": "ok", "error": None})
    batch.pop("_id", None)
    return batch


def undo(tenant_id: str, batch_id: str) -> Optional[dict]:
    batch = repo.find_one(tenant_id, "fd_import_batches", {"id": batch_id, "status": "active"})
    if not batch:
        return None
    removed = repo.delete_batch(tenant_id, batch["collection"], batch_id)
    prior = repo.find_one(tenant_id, "fd_import_undo", {"batch_id": batch_id})
    if prior:
        repo.restore(tenant_id, batch["collection"], prior["prior"])
    repo.update(tenant_id, "fd_import_batches", {"id": batch_id}, {"status": "undone", "undone_at": repo.now_iso()})
    repo.update(tenant_id, "fd_sync_runs", {"id": batch_id}, {"result": "undone"})
    return {"batch_id": batch_id, "removed": removed, "restored": len(prior["prior"]) if prior else 0}
