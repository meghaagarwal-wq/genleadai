"""Pure metric functions. Python computes every figure; nothing here touches the DB.

Each function returns {"value", "records", ...}; `records` are exactly the rows
that add up to the value, so drilldowns always match the number shown.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from services.lead_channels import normalize_channel
from services.metrics.leads import group_people, person_keys
from services.metrics.tz import in_period

EXISTING = "existing_customers"
UNKNOWN = "unknown"
NON_SCALABLE = {"referral", EXISTING, UNKNOWN}
LABELS = {
    "google_paid": "Google Ads", "meta_paid": "Meta Ads", "linkedin_paid": "LinkedIn Ads", "bing_paid": "Microsoft Ads",
    "linkedin_outreach": "LinkedIn outreach", "email_outreach": "Email outreach", "referral": "Referrals",
    "google_organic": "Google search", "meta_organic": "Facebook & Instagram (unpaid)", "events": "Events",
    "partners": "Partners", EXISTING: "Existing customers", UNKNOWN: "Unknown",
}
_FOUNDER_ALIASES = {
    "referral": "referral", "referrals": "referral", "word of mouth": "referral",
    "linkedin outreach": "linkedin_outreach", "linkedin_outreach": "linkedin_outreach",
    "email outreach": "email_outreach", "email_outreach": "email_outreach", "cold email": "email_outreach",
    "events": "events", "event": "events", "partners": "partners", "partner": "partners",
    "existing customer": EXISTING, "existing customers": EXISTING, "existing_customers": EXISTING,
    "google ads": "google_paid", "meta ads": "meta_paid", "facebook ads": "meta_paid",
}


def label(channel: str) -> str:
    return LABELS.get(channel) or channel.replace("_", " ").title()


def founder_channel(raw: Optional[str], medium: Optional[str] = None) -> str:
    """Map a raw channel value to a founder channel. Unclear -> unknown (never guessed)."""
    v = (raw or "").strip().lower()
    if not v:
        return UNKNOWN
    if v in _FOUNDER_ALIASES:
        return _FOUNDER_ALIASES[v]
    if v in LABELS:
        return v
    return normalize_channel(utm_source=v, utm_medium=medium)["channel"]


def _q(x: Decimal) -> int:
    return int(x.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _deal_date(d: dict) -> Optional[str]:
    return d.get("_won_local")


# ── revenue ─────────────────────────────────────────────────────────
def revenue_b2b(deals: list, period: dict) -> dict:
    """Value of deals won in the period, by won date. Unsigned wins are counted and flagged."""
    rows = [d for d in deals if d.get("status") == "won" and in_period(_deal_date(d), period)]
    flagged = [d for d in rows if d.get("signed_agreement") is False]
    return {"value": sum(int(d["value_minor"]) for d in rows), "records": rows,
            "flags": [{"deal": d.get("name"), "flag": "no signed agreement"} for d in flagged]}


def revenue_b2c(transactions: list, period: dict) -> dict:
    """Paid orders less refunds; cancelled and unpaid orders are excluded."""
    rows = []
    for t in transactions:
        if not in_period(t.get("_local_date"), period):
            continue
        if t.get("kind") == "order" and t.get("status") == "paid":
            rows.append({**t, "_signed_minor": int(t["amount_minor"])})
        elif t.get("kind") == "refund" and t.get("status") in ("paid", "refunded", "completed"):
            rows.append({**t, "_signed_minor": -abs(int(t["amount_minor"]))})
    return {"value": sum(r["_signed_minor"] for r in rows), "records": rows, "flags": []}


# ── leads ───────────────────────────────────────────────────────────
def lead_people(leads: list, period: dict) -> dict:
    """People with at least one lead record in the period, each counted once across sources."""
    rows = [lead for lead in leads if in_period(lead.get("_local_date"), period)]
    people = group_people(rows)
    reps = []
    for group in people:
        g = sorted(group, key=lambda r: r.get("_local_date") or "")
        first = g[0]
        known = [r for r in g if (r.get("channel") or UNKNOWN) != UNKNOWN]
        reps.append({**first, "channel": (known[-1] if known else first).get("channel") or UNKNOWN,
                     "records_merged": len(g), "qualified": any(r.get("qualified") for r in g)})
    return {"value": len(reps), "records": reps, "raw_count": len(rows)}


# ── channel credit ──────────────────────────────────────────────────
def credit_channel(sale: dict, leads: list, prior_customer_keys: set) -> tuple:
    """Last known non-direct channel before the sale; existing customers kept separate; else Unknown."""
    keys = person_keys({"email": sale.get("customer_email") or sale.get("lead_email"),
                        "phone": sale.get("customer_phone") or sale.get("lead_phone")})
    if sale.get("deal_type") in ("existing", "renewal", "upsell", "repeat") or (keys & prior_customer_keys):
        return EXISTING, "existing customer"
    when = sale.get("_won_local") or sale.get("_local_date") or "9999-12-31"
    if keys:
        touches = [lead for lead in leads if person_keys(lead) & keys and (lead.get("_local_date") or "") <= when
                   and (lead.get("channel") or UNKNOWN) not in (UNKNOWN, "direct")]
        if touches:
            last = max(touches, key=lambda r: r.get("_local_date") or "")
            return last["channel"], f"lead record {last.get('source')}:{last.get('source_id')}"
    if sale.get("channel") and sale["channel"] not in (UNKNOWN, "direct"):
        return sale["channel"], "source system's own channel field"
    return UNKNOWN, "no evidence"


def revenue_by_channel(sales: list, leads: list, prior_customer_keys: set, amount_key: str) -> dict:
    by: dict = {}
    for s in sales:
        ch, why = credit_channel(s, leads, prior_customer_keys)
        b = by.setdefault(ch, {"channel": ch, "label": label(ch), "revenue_minor": 0, "sales": 0, "records": []})
        b["revenue_minor"] += int(s[amount_key])
        b["sales"] += 1 if int(s[amount_key]) > 0 else 0
        b["records"].append({**s, "_credited_to": ch, "_credit_reason": why})
    return by


def spend_by_channel(ad_rows: list, cost_rows: list, period: dict) -> dict:
    by: dict = {}
    for r in ad_rows + cost_rows:
        if not in_period(r.get("_local_date"), period):
            continue
        b = by.setdefault(r["channel"], {"spend_minor": 0, "records": []})
        b["spend_minor"] += int(r["amount_minor"])
        b["records"].append(r)
    return by


def marketing_return(revenue_minor: Optional[int], spend_minor: Optional[int]) -> Optional[float]:
    """Revenue credited to a channel divided by its spend. None when spend is zero or missing."""
    if revenue_minor is None or not spend_minor:
        return None
    return float((Decimal(revenue_minor) / Decimal(spend_minor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ── pipeline + forecast ─────────────────────────────────────────────
def likely_minor(deal: dict) -> int:
    return _q(Decimal(int(deal["value_minor"])) * Decimal(str(deal.get("probability") or 0)))


def open_pipeline(deals: list) -> dict:
    rows = [d for d in deals if d.get("status") == "open"]
    return {"value": sum(int(d["value_minor"]) for d in rows), "records": rows}


def likely_value(deals: list) -> dict:
    rows = [{**d, "_likely_minor": likely_minor(d)} for d in deals if d.get("status") == "open"]
    return {"value": sum(r["_likely_minor"] for r in rows), "records": rows}


def forecast_b2b(revenue_so_far: int, deals: list, period: dict) -> dict:
    """Revenue so far plus the likely value of open deals expected to close by month end."""
    due = [{**d, "_likely_minor": likely_minor(d)} for d in deals
           if d.get("status") == "open" and d.get("expected_close")
           and period["from"] <= str(d["expected_close"])[:10] <= period["month_end"]]
    return {"value": revenue_so_far + sum(d["_likely_minor"] for d in due), "records": due}


def forecast_b2c(revenue_so_far: int, period: dict) -> dict:
    """Revenue so far / days elapsed x real days in the month."""
    elapsed = period["days_elapsed"]
    if elapsed <= 0:
        return {"value": None, "records": []}
    return {"value": _q(Decimal(revenue_so_far) / Decimal(elapsed) * Decimal(period["days_in_month"])), "records": []}


def gap_closers(revenue_so_far: int, target_minor: Optional[int], due_deals: list) -> list:
    """Smallest set of due-this-month deals (largest first) that, won at full value, reaches target."""
    if not target_minor or revenue_so_far >= target_minor:
        return []
    picked, total = [], revenue_so_far
    for d in sorted(due_deals, key=lambda x: -int(x["value_minor"])):
        picked.append(d)
        total += int(d["value_minor"])
        if total >= target_minor:
            return picked
    return []


# ── funnel + stuck ──────────────────────────────────────────────────
FUNNEL_STAGES = ["qualified", "proposal", "won"]


def funnel(lead_count: int, stage_history: list, period: dict) -> list:
    out = [{"stage": "leads", "count": lead_count}]
    for st in FUNNEL_STAGES:
        ids = {h["deal_id"] for h in stage_history
               if (h.get("new_stage") or "").lower() == st and in_period(h.get("_local_date"), period)}
        out.append({"stage": st, "count": len(ids), "deal_ids": sorted(ids)})
    return out


def stuck_deals(deals: list, activities: list, today: str, quiet_days: int = 7) -> list:
    """Open deals past expected date, quiet for N days, or with no next step. Missing activity = not tracked."""
    from datetime import date
    last_by_deal: dict = {}
    for a in activities:
        d = a.get("_local_date")
        if d and d > last_by_deal.get(a.get("deal_id"), ""):
            last_by_deal[a["deal_id"]] = d
    out = []
    for d in deals:
        if d.get("status") != "open":
            continue
        reasons = []
        exp = str(d.get("expected_close") or "")[:10]
        if exp and exp < today:
            reasons.append(f"past expected date ({exp})")
        last = last_by_deal.get(d.get("source_id"))
        if last is None:
            activity = "not tracked"
        else:
            idle = (date.fromisoformat(today) - date.fromisoformat(last)).days
            activity = f"{idle} days since last activity"
            if idle >= quiet_days:
                reasons.append(activity)
        if not (d.get("next_step") or "").strip():
            reasons.append("no next step")
        if reasons:
            out.append({**d, "_reasons": reasons, "_activity": activity})
    return out


def qualify_rate(people: list) -> dict:
    by: dict = {}
    for p in people:
        b = by.setdefault(p.get("channel") or UNKNOWN, {"leads": 0, "qualified": 0, "tracked": 0})
        b["leads"] += 1
        if p.get("qualified") is not None:
            b["tracked"] += 1
        if p.get("qualified"):
            b["qualified"] += 1
    return by


def simulate_move(from_ch: dict, to_ch: dict, amount_minor: int) -> Optional[int]:
    """Estimated: moved spend earns half the destination's current return; source loses its average return."""
    fr = from_ch.get("ratio_exact", from_ch.get("return"))
    to = to_ch.get("ratio_exact", to_ch.get("return"))
    if fr is None or to is None or amount_minor <= 0:
        return None
    gain = Decimal(amount_minor) * Decimal(str(to)) * Decimal("0.5")
    loss = Decimal(amount_minor) * Decimal(str(fr))
    return _q(gain - loss)
