"""Founder dashboard orchestration: load -> convert -> calculate -> check -> result shape."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional

from deps import db
from services.metrics import calc, checks, definitions, fx
from services.metrics import repository as repo
from services.metrics.leads import person_keys
from services.metrics.money import fmt, money, ratio_display
from services.metrics.tz import local_date, month_period, today_local

DEMO_TENANT = "ten_demo"
SOURCE_NAMES = {"csv:deals": "CSV: deals", "csv:leads": "CSV: leads", "csv:orders": "CSV: orders",
                "csv:ad_spend": "CSV: ad spend", "csv:channel_costs": "CSV: channel costs",
                "csv:stage_history": "CSV: stage history", "csv:activities": "CSV: deal activity",
                "aria": "ARIA lead capture", "demo": "Sample data", "google_ads": "Google Ads", "meta_ads": "Meta Ads",
                "hubspot": "HubSpot"}


def source_name(s: str) -> str:
    return SOURCE_NAMES.get(s, s)


class Ctx:
    def __init__(self, tenant: dict, view: Optional[str] = None, today: Optional[date] = None):
        self.tenant_id = tenant["id"]
        self.settings = repo.get_settings(self.tenant_id)
        self.tz = self.settings["timezone"]
        self.today = today or today_local(self.tz)
        self.period = month_period(self.today)
        self.mode = tenant.get("mode") or (tenant.get("settings") or {}).get("workspace_type") or "hybrid"
        self.view = view if self.mode == "hybrid" and view in ("b2b", "b2c", "combined") else (
            "combined" if self.mode == "hybrid" else self.mode)
        self.currency = self.settings["reporting_currency"] or tenant.get("currency") or "USD"
        self.is_demo = self.tenant_id == DEMO_TENANT
        self.now = datetime.now(timezone.utc).isoformat()


def _q(ctx: Ctx) -> dict:
    return {"is_demo": ctx.is_demo}


def _convert(ctx: Ctx, rows: list, amount_key: str, date_key: str) -> tuple:
    """Rows in the reporting currency are kept; others only with a stored rate. Never mixed silently."""
    ok, missing, rates = [], {}, {}
    for r in rows:
        cur = r.get("currency") or ctx.currency
        if cur == ctx.currency:
            ok.append(r)
            continue
        rate = fx.RATE_SOURCE.rate_on_or_before(ctx.tenant_id, cur, ctx.currency, r.get(date_key) or ctx.today.isoformat())
        if not rate:
            missing[cur] = missing.get(cur, 0) + int(r[amount_key])
            continue
        rates[cur] = {"base": cur, "quote": ctx.currency, "rate": rate["rate"], "date": rate["date"]}
        ok.append({**r, "original_minor": r[amount_key], "original_currency": cur,
                   amount_key: int(round(int(r[amount_key]) * float(rate["rate"])))})
    return ok, missing, list(rates.values())


def load(ctx: Ctx) -> dict:
    t, tz, q = ctx.tenant_id, ctx.tz, _q(ctx)
    deals = [{**d, "_won_local": local_date(d, "won_date", "won_at", tz)} for d in repo.find(t, "fd_deals", q)]
    leads = [{**x, "_local_date": local_date(x, "created_date", "created_at", tz)} for x in repo.find(t, "fd_leads", q)]
    tx = [{**x, "_local_date": local_date(x, "date", "at", tz)} for x in repo.find(t, "fd_transactions", q)]
    ads = [{**x, "_local_date": x.get("date"), "amount_minor": x.get("spend_minor")} for x in repo.find(t, "fd_ad_spend_daily", q)]
    costs = [{**x, "_local_date": x.get("date")} for x in repo.find(t, "fd_channel_costs", q)]
    hist = [{**x, "_local_date": local_date(x, "changed_date", "changed_at", tz)} for x in repo.find(t, "fd_deal_stage_history", q)]
    acts = [{**x, "_local_date": local_date(x, "date", "at", tz)} for x in repo.find(t, "fd_deal_activities", q)]
    if any(d.get("source") == "hubspot" for d in deals):  # a connected CRM replaces CSV deals
        deals = [d for d in deals if d.get("source") == "hubspot"]
        hist = [h for h in hist if h.get("source") == "hubspot"]
        acts = [a for a in acts if a.get("source") == "hubspot"]
    if ctx.mode == "hybrid" and ctx.view in ("b2b", "b2c"):
        keep = lambda r: (r.get("segment") or "b2b") == ctx.view  # noqa: E731
        leads, ads, costs = [x for x in leads if keep(x)], [x for x in ads if keep(x)], [x for x in costs if keep(x)]
    data = {"leads": leads, "hist": hist, "acts": acts, "missing": {}, "rates": []}
    for key, rows, amt, dk in (("deals", deals, "value_minor", "_won_local"), ("tx", tx, "amount_minor", "_local_date"),
                               ("ads", ads, "amount_minor", "_local_date"), ("costs", costs, "amount_minor", "_local_date")):
        ok, miss, rates = _convert(ctx, rows, amt, dk)
        data[key] = ok
        for cur, m in miss.items():
            data["missing"].setdefault(key, {})[cur] = m
        data["rates"] += rates
    data["waiting"] = [d for d in data["deals"] if d.get("segment") == "b2c"]
    data["deals"] = [d for d in data["deals"] if d.get("segment") != "b2c"]
    data["fresh"] = checks.freshness(repo.find(t, "fd_sync_runs"))
    data["defs"] = definitions.current(t)
    data["targets"] = repo.find(t, "fd_targets", {"month": ctx.today.strftime("%Y-%m")})
    data["source_totals"] = repo.find(t, "fd_source_totals", {"period": ctx.today.strftime("%Y-%m")})
    return data


def result(ctx: Ctx, data: dict, metric: str, value, *, unit: str, sources: list, connected: bool,
           def_key: Optional[str] = None, mismatch: bool = False, reason: Optional[str] = None,
           missing_key: Optional[str] = None, period: Optional[dict] = None, ref: Optional[str] = None) -> dict:
    d = data["defs"].get(def_key or metric) or {}
    names = sorted({source_name(s) for s in sources})
    status, why = checks.status_for(names, data["fresh"], mismatch, connected)
    if missing_key and data["missing"].get(missing_key) and status == "ok":
        status = "partial"
        why = "Amounts in " + ", ".join(sorted(data["missing"][missing_key])) + \
              f" are shown separately. Import an exchange rate to {ctx.currency} to combine them."
    if not connected:
        value = None
    p = period or ctx.period
    out = {
        "metric": metric, "value": value, "unit": unit,
        "currency": ctx.currency if unit == "money" else None,
        "period": {"from": p["from"], "to": p["to"]},
        "trust": d.get("trust") or definitions.TRUST.get(def_key or metric, "judged"),
        "status": status, "reason": reason if not connected else why,
        "sources": [{"name": n, "synced_at": (data["fresh"].get(n) or {}).get("last_good")} for n in names],
        "last_checked_at": ctx.now, "definition_version": d.get("version"),
        "definition_approved": bool(d.get("approved_by")), "ref": ref,
    }
    if unit == "money":
        out["display"] = fmt(value, ctx.currency)
        if missing_key and data["missing"].get(missing_key):
            out["separate_currencies"] = [money(m, c) for c, m in data["missing"][missing_key].items()]
    elif unit == "ratio":
        out["display"] = ratio_display(value)
    else:
        out["display"] = None if value is None else f"{value:,}"
    if data["rates"]:
        out["rates_used"] = data["rates"]
    return out


def _target(ctx: Ctx, targets: list) -> Optional[int]:
    by = {t["metric"]: int(t["amount_minor"]) for t in targets}
    if ctx.view == "b2b":
        return by.get("revenue_b2b", by.get("revenue"))
    if ctx.view == "b2c":
        return by.get("revenue_b2c", by.get("revenue"))
    if "revenue" in by:
        return by["revenue"]
    parts = [by[k] for k in ("revenue_b2b", "revenue_b2c") if k in by]
    return sum(parts) if parts else None


def _srcs(rows: list) -> list:
    return sorted({r.get("source") for r in rows if r.get("source")})


def _prior_customer_keys(deals: list, tx: list, period: dict) -> set:
    keys = set()
    for d in deals:
        if d.get("status") == "won" and (d.get("_won_local") or "") < period["from"]:
            keys |= person_keys({"email": d.get("lead_email"), "phone": d.get("lead_phone")})
    for t in tx:
        if t.get("kind") == "order" and t.get("status") == "paid" and (t.get("_local_date") or "") < period["from"]:
            keys |= person_keys({"email": t.get("customer_email"), "phone": t.get("customer_phone")})
    return keys


def compute(ctx: Ctx, period: Optional[dict] = None) -> dict:
    """Every figure for one period, plus `refs` (the records behind each number)."""
    data = load(ctx)
    p = period or ctx.period
    refs: dict = {}
    use_b2b = ctx.view in ("b2b", "combined")
    use_b2c = ctx.view in ("b2c", "combined")

    rb = calc.revenue_b2b(data["deals"], p) if use_b2b else {"value": 0, "records": [], "flags": []}
    rc = calc.revenue_b2c(data["tx"], p) if use_b2c else {"value": 0, "records": []}
    revenue_minor = rb["value"] + rc["value"]
    rev_sources = _srcs(rb["records"]) + _srcs(rc["records"]) or (["csv:deals"] if use_b2b else ["csv:orders"])
    rev_connected = bool((use_b2b and data["deals"]) or (use_b2c and data["tx"]))
    refs["revenue"] = {"rows": rb["records"] + rc["records"], "amount_key": "_revenue_minor", "total": revenue_minor}
    for r in rb["records"]:
        r["_revenue_minor"] = int(r["value_minor"])
    for r in rc["records"]:
        r["_revenue_minor"] = r["_signed_minor"]

    # reconciliation of exact revenue against the source's own total
    mism = False
    seg = {"b2b": ("b2b", None), "b2c": ("b2c", None)}.get(ctx.view)
    rev_totals = [st for st in data["source_totals"] if st["metric"] == "revenue"]
    if seg:
        rev_totals = [st for st in rev_totals if st.get("segment") in seg]
    elif len({st.get("segment") for st in rev_totals}) > 1:
        rev_totals = [{"metric": "revenue", "source": "All tools", "period": rev_totals[0]["period"],
                       "amount_minor": sum(int(x["amount_minor"]) for x in rev_totals),
                       "reason": "; ".join(x.get("reason") or "" for x in rev_totals)}]
    recs = []
    for st in rev_totals:
        rec = checks.reconcile(revenue_minor, int(st["amount_minor"]), ctx.settings["mismatch_threshold_pct"])
        recs.append({"metric": "revenue", "source": st["source"], "source_total": int(st["amount_minor"]),
                     "aria_total": revenue_minor, "reason": st.get("reason"), "result": rec["result"]})
        if seg or ctx.mode != "hybrid":
            repo.upsert_many(ctx.tenant_id, "fd_reconciliations", [{
                "metric": "revenue", "source": st["source"], "period": st["period"], "aria_total": revenue_minor,
                "source_total": int(st["amount_minor"]), "gap": rec["gap"], "gap_pct": rec["gap_pct"],
                "result": rec["result"], "reason": st.get("reason"), "checked_at": ctx.now, "is_demo": ctx.is_demo}])
        mism = mism or rec["result"] == "mismatch"

    rev_def = "revenue_b2b" if ctx.view == "b2b" else "revenue_b2c" if ctx.view == "b2c" else "revenue_b2b"
    revenue = result(ctx, data, "revenue", revenue_minor, unit="money", sources=rev_sources, connected=rev_connected,
                     def_key=rev_def, mismatch=mism, missing_key="deals" if use_b2b else "tx", period=p, ref="revenue",
                     reason="Import deals or orders by CSV, or connect your CRM.")

    # forecast
    fb = calc.forecast_b2b(rb["value"], data["deals"], p) if use_b2b else {"value": 0, "records": []}
    fc = calc.forecast_b2c(rc["value"], p) if use_b2c else {"value": 0}
    fval = None if fc["value"] is None else (fb["value"] if use_b2b else 0) + (fc["value"] if use_b2c else 0)
    refs["forecast_due"] = {"rows": fb["records"], "amount_key": "_likely_minor",
                            "total": sum(r["_likely_minor"] for r in fb["records"])}
    forecast = result(ctx, data, "forecast", fval, unit="money", sources=rev_sources, connected=rev_connected,
                      def_key="forecast_b2c" if ctx.view == "b2c" else "forecast_b2b", period=p, missing_key="deals",
                      reason="Import deals or orders by CSV, or connect your CRM.")
    target_minor = _target(ctx, data["targets"])

    # leads
    lp = calc.lead_people(data["leads"], p)
    refs["leads"] = {"rows": lp["records"], "amount_key": None, "total": lp["value"]}
    leads = result(ctx, data, "leads", lp["value"], unit="count", sources=_srcs(data["leads"]),
                   connected=bool(data["leads"]), period=p, ref="leads",
                   reason="Import leads by CSV, or capture them with ARIA.")

    # channels
    sales = [r for r in rb["records"]] + [r for r in rc["records"]]
    for s in rb["records"]:
        s["_amt"] = int(s["value_minor"])
    for s in rc["records"]:
        s["_amt"] = s["_signed_minor"]
    prior = _prior_customer_keys(data["deals"], data["tx"], p)
    by_rev = calc.revenue_by_channel(sales, data["leads"], prior, "_amt")
    by_spend = calc.spend_by_channel(data["ads"], data["costs"], p)
    people_by_ch: dict = {}
    for person in lp["records"]:
        people_by_ch.setdefault(person["channel"], []).append(person)
    channels = []
    for ch in sorted(set(by_rev) | set(by_spend) | set(people_by_ch) | {calc.EXISTING, calc.UNKNOWN}):
        rv, sp = by_rev.get(ch, {}), by_spend.get(ch, {})
        rev_m, sp_m = rv.get("revenue_minor", 0), sp.get("spend_minor")
        ret = calc.marketing_return(rev_m, sp_m)
        channels.append({"channel": ch, "label": calc.label(ch), "revenue": money(rev_m, ctx.currency),
                         "spend": money(sp_m, ctx.currency) if sp_m is not None else None,
                         "leads": len(people_by_ch.get(ch, [])), "customers": rv.get("sales", 0),
                         "return": ret, "return_display": ratio_display(ret),
                         "ratio_exact": (rev_m / sp_m) if sp_m else None,
                         "cost_per_customer": money(sp_m // rv["sales"], ctx.currency) if sp_m and rv.get("sales") else None,
                         "scalable": ch not in calc.NON_SCALABLE or ch in ctx.settings["scalable_channels"]})
        refs[f"channel:{ch}:revenue"] = {"rows": rv.get("records", []), "amount_key": "_amt", "total": rev_m}
        refs[f"channel:{ch}:spend"] = {"rows": sp.get("records", []), "amount_key": "amount_minor", "total": sp_m or 0}
        refs[f"channel:{ch}:leads"] = {"rows": people_by_ch.get(ch, []), "amount_key": None,
                                       "total": len(people_by_ch.get(ch, []))}
    channels.sort(key=lambda c: -(c["revenue"]["minor"] or 0))
    paid_rev = sum(c["revenue"]["minor"] for c in channels if c["spend"])
    total_spend = sum(s["spend_minor"] for s in by_spend.values())
    spend_sources = _srcs(data["ads"]) + _srcs(data["costs"])
    mret = result(ctx, data, "marketing_return", calc.marketing_return(paid_rev, total_spend), unit="ratio",
                  sources=spend_sources + rev_sources, connected=bool(spend_sources) and rev_connected, period=p,
                  reason="Import ad spend or channel costs by CSV, or connect Google Ads / Meta Ads.")
    spend = result(ctx, data, "ad_spend", total_spend, unit="money", sources=spend_sources,
                   connected=bool(spend_sources), period=p, missing_key="ads",
                   reason="Import ad spend or channel costs by CSV, or connect Google Ads / Meta Ads.")
    channel_sum = sum(c["revenue"]["minor"] for c in channels)

    # pipeline (as of now, not period-bound). B2C "pipeline" = waiting revenue (quotes, carts, reorders).
    pool = (data["deals"] if use_b2b else []) + (data["waiting"] if use_b2c else [])
    op, lv = calc.open_pipeline(pool), calc.likely_value(pool)
    refs["open_pipeline"] = {"rows": op["records"], "amount_key": "value_minor", "total": op["value"]}
    refs["likely_value"] = {"rows": lv["records"], "amount_key": "_likely_minor", "total": lv["value"]}
    deal_srcs = _srcs(pool)
    why = "Import deals by CSV, or connect your CRM." if use_b2b else \
        "Import waiting revenue (quotes, unfinished carts, reorders) by CSV."
    open_r = result(ctx, data, "open_pipeline", op["value"], unit="money", sources=deal_srcs, connected=bool(pool),
                    missing_key="deals", ref="open_pipeline", reason=why)
    likely_r = result(ctx, data, "likely_value", lv["value"], unit="money", sources=deal_srcs, connected=bool(pool),
                      missing_key="deals", ref="likely_value", reason=why)
    return {"ctx": ctx, "data": data, "refs": refs, "period": p, "revenue": revenue, "forecast": forecast,
            "target_minor": target_minor, "leads": leads, "lead_raw": lp["raw_count"], "channels": channels,
            "channel_sum_minor": channel_sum, "marketing_return": mret, "spend": spend, "open_pipeline": open_r,
            "likely_value": likely_r, "due_deals": fb["records"], "flags": rb["flags"], "rb": rb, "rc": rc, "recs": recs}


SNAPSHOT_METRICS = ("revenue", "forecast", "leads", "marketing_return", "ad_spend", "open_pipeline", "likely_value")


def save_snapshots(res: dict) -> None:
    ctx = res["ctx"]
    rows = []
    for key in ("revenue", "forecast", "leads", "marketing_return", "spend", "open_pipeline", "likely_value"):
        m = res[key]
        rows.append({"metric": m["metric"], "period": ctx.today.strftime("%Y-%m"), "view": ctx.view,
                     "calculated_date": ctx.today.isoformat(), "value": m["value"], "status": m["status"],
                     "definition_version": m["definition_version"], "inputs": {"sources": m["sources"]},
                     "calculated_at": ctx.now, "is_demo": ctx.is_demo})
    repo.upsert_many(ctx.tenant_id, "fd_metric_snapshots", rows)


def sync_aria_leads(tenant_id: str) -> int:
    """Mirror ARIA's own captured leads into fd_leads (idempotent). Never for the demo tenant."""
    if tenant_id == DEMO_TENANT:
        return 0
    started = repo.now_iso()
    docs = []
    for lead in db["leads"].find({"tenant_id": tenant_id}, {"_id": 0, "id": 1, "email": 1, "phone": 1, "name": 1,
                                                           "company": 1, "created_at": 1, "updated_at": 1,
                                                           "source_channel": 1, "channel": 1, "utm_source": 1,
                                                           "utm_medium": 1, "icp_score": 1}):
        ch_doc = lead.get("channel") if isinstance(lead.get("channel"), dict) else {}
        raw = ch_doc.get("channel") or lead.get("utm_source") or lead.get("source_channel")
        ch = calc.founder_channel(raw if raw != "website_widget" else None, lead.get("utm_medium"))
        docs.append({"source": "aria", "source_id": lead["id"], "email": lead.get("email"), "phone": lead.get("phone"),
                     "name": lead.get("name"), "company": lead.get("company"), "created_at": lead.get("created_at"),
                     "source_updated_at": lead.get("updated_at") or lead.get("created_at"), "channel": ch,
                     "icp_score": lead.get("icp_score"), "qualified": None, "is_demo": False})
    repo.upsert_many(tenant_id, "fd_leads", docs)
    repo.insert(tenant_id, "fd_sync_runs", {"id": f"run_{datetime.now(timezone.utc).timestamp()}", "source": "ARIA lead capture",
                                           "kind": "internal", "started": started, "finished": repo.now_iso(),
                                           "records_read": len(docs), "result": "ok", "error": None})
    return len(docs)


def last_90(ctx: Ctx) -> dict:
    start = (ctx.today - timedelta(days=89)).isoformat()
    return {"from": start, "to": ctx.today.isoformat(), "month_end": ctx.today.isoformat(),
            "days_in_month": 90, "days_elapsed": 90}
