"""Metric definitions: versioned, approved by the founder. Old snapshots keep their version."""
from __future__ import annotations

from services.metrics import repository as repo

DEFAULTS = [
    ("revenue_b2b", "Value of deals won in the period, by won date. Wins without a signed agreement are flagged.",
     "exact", ["CSV: deals"]),
    ("revenue_b2c", "Paid orders less refunds and cancellations.", "exact", ["CSV: orders"]),
    ("leads", "One person, matched by normalised email, then phone, counted once across every source.",
     "judged", ["CSV: leads", "ARIA lead capture"]),
    ("channel_credit", "Last known non-direct channel before the deal or order. Repeat buyers count as "
     "Existing customers. Unknown when there is no evidence.", "judged", ["CSV: leads", "CSV: deals"]),
    ("marketing_return", "Revenue credited to a channel divided by its spend. Empty when spend is zero.",
     "judged", ["CSV: ad spend", "CSV: channel costs"]),
    ("open_pipeline", "Total value of open deals.", "exact", ["CSV: deals"]),
    ("likely_value", "Each open deal's value multiplied by its chance of closing.", "estimated", ["CSV: deals"]),
    ("forecast_b2b", "Revenue so far, plus the likely value of open deals due this month.", "estimated",
     ["CSV: deals"]),
    ("forecast_b2c", "Revenue so far, divided by days elapsed, multiplied by the real number of days in the month.",
     "estimated", ["CSV: orders"]),
    ("ad_spend", "What the ad platforms and your cost entries say was spent.", "exact",
     ["CSV: ad spend", "CSV: channel costs"]),
]
TRUST = {m: t for m, _, t, _ in DEFAULTS}


def ensure(tenant_id: str) -> None:
    for metric, meaning, trust, sources in DEFAULTS:
        if not repo.find_one(tenant_id, "fd_metric_definitions", {"metric": metric}):
            repo.upsert_many(tenant_id, "fd_metric_definitions", [{
                "metric": metric, "version": 1, "meaning": meaning, "trust": trust, "source_priority": sources,
                "approved_by": None, "approved_at": None, "created_at": repo.now_iso(),
            }])


def current(tenant_id: str) -> dict:
    """Latest version per metric (approved or not)."""
    ensure(tenant_id)
    out: dict = {}
    for d in repo.find(tenant_id, "fd_metric_definitions", sort=[("version", 1)]):
        out[d["metric"]] = d
    return out


def approve(tenant_id: str, metric: str, version: int, user_email: str) -> bool:
    return repo.update(tenant_id, "fd_metric_definitions", {"metric": metric, "version": version},
                       {"approved_by": user_email, "approved_at": repo.now_iso()}) > 0


def new_version(tenant_id: str, metric: str, meaning: str, source_priority: list) -> dict:
    cur = current(tenant_id)[metric]
    doc = {"metric": metric, "version": cur["version"] + 1, "meaning": meaning.strip()[:500],
           "trust": cur["trust"], "source_priority": source_priority or cur["source_priority"],
           "approved_by": None, "approved_at": None, "created_at": repo.now_iso()}
    repo.upsert_many(tenant_id, "fd_metric_definitions", [doc])
    return doc
