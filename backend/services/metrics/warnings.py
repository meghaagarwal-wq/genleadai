"""Early warnings: rules over the same computed figures the dashboard shows. Python decides; nothing is guessed."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from services.metrics import calc, checks
from services.metrics import repository as repo
from services.metrics.money import fmt

MIN_B2C_DAYS = 5
LOSING_SHARE = 0.05


def _held(*metrics) -> Optional[str]:
    for m in metrics:
        if m and m.get("status") in ("stale", "mismatch"):
            return f"Held until checked: {m.get('reason') or 'the data behind it is out of date.'}"
    return None


def _w(key, kind, severity, title, detail, *, held=None, money_minor=None, link="/app/founder/today") -> dict:
    return {"key": key, "kind": kind, "severity": severity, "title": title, "detail": detail,
            "held": held, "money_minor": money_minor, "link": link}


def _forecast(ctx, res) -> list:
    f, r, t = res["forecast"], res["revenue"], res["target_minor"]
    if f["value"] is None or not t or f["value"] >= t:
        return []
    if ctx.view == "b2c" and ctx.period["days_elapsed"] < MIN_B2C_DAYS:
        return []
    cur, month = ctx.currency, ctx.today.strftime("%B")
    gap = t - f["value"]
    left = (date.fromisoformat(ctx.period["month_end"]) - ctx.today).days
    out = [_w(f"forecast_below_target:{ctx.today:%Y-%m}", "forecast_below_target", "high" if gap * 10 >= t else "medium",
              f"{month} is heading for {f['display']}, {fmt(gap, cur)} short of target",
              f"Forecast {f['display']} against a target of {fmt(t, cur)}, with {left} day{'s' if left != 1 else ''} left.",
              held=_held(f, r), money_minor=gap, link="/app/founder/pipeline")]
    if ctx.view != "b2c" and not calc.gap_closers(r["value"] or 0, t, res["due_deals"]):
        best = (r["value"] or 0) + sum(int(d["value_minor"]) for d in res["due_deals"])
        if best < t:
            out.append(_w(f"gap_not_closable:{ctx.today:%Y-%m}", "gap_not_closable", "high",
                          f"Even if every deal due in {month} closes, you finish {fmt(t - best, cur)} short",
                          "Bring forward deals expected next month, or add new deals that can close this month.",
                          held=_held(f, r), money_minor=t - best, link="/app/founder/pipeline"))
    return out


def _daily_spend(ads: list, costs: list, channel: str, today: date) -> tuple:
    by: dict = {}
    for row in ads + costs:
        if row.get("channel") == channel and row.get("_local_date"):
            by[row["_local_date"]] = by.get(row["_local_date"], 0) + int(row.get("amount_minor") or 0)
    hist = [by.get((today - timedelta(days=i)).isoformat(), 0) for i in range(28, 0, -1)]
    return hist, by.get(today.isoformat(), 0)


def _channels(ctx, res) -> list:
    chans = res["channels"]
    total = sum((c["spend"] or {}).get("minor") or 0 for c in chans)
    out = []
    for c in chans:
        sp = (c["spend"] or {}).get("minor") or 0
        if not sp or c["return"] is None or c["return"] >= 1 or sp < LOSING_SHARE * total:
            continue
        hist, today_v = _daily_spend(res["data"]["ads"], res["data"]["costs"], c["channel"], ctx.today)
        jump = checks.odd_jump(hist, today_v) if today_v else {"odd": False}
        held = _held(res["spend"], res["revenue"]) or (
            f"Held until checked: today's {c['label']} spend looks unusual against the last 28 days." if jump["odd"] else None)
        out.append(_w(f"losing_channel:{c['channel']}:{ctx.today:%Y-%m}", "losing_channel",
                      "high" if c["return"] < 0.5 else "medium", f"{c['label']} is losing money",
                      f"{c['spend']['display']} spent this month has brought back {c['revenue']['display']} "
                      f"({c['return_display']} return).", held=held, money_minor=sp - (c["revenue"]["minor"] or 0),
                      link="/app/founder/channels"))
    return out


def _data(ctx, res) -> list:
    out = []
    if res["revenue"]["status"] == "mismatch":
        out.append(_w(f"mismatch:revenue:{ctx.today:%Y-%m}", "mismatch", "medium", "Your tools disagree on revenue",
                      "ARIA's revenue differs from your tool's own total by more than the allowed gap.",
                      link="/app/founder/sources"))
    for s in res["data"]["fresh"].values():
        if s.get("stale") and s.get("kind") != "csv":
            when = s.get("last_good")
            detail = s.get("last_error") or ("No successful sync yet." if not when else "Numbers from it may be out of date.")
            out.append(_w(f"stale:{s['source']}", "stale_source", "medium", f"{s['source']} is out of date", detail,
                          link="/app/founder/sources"))
    return out


def evaluate(ctx, res) -> list:
    out = _forecast(ctx, res) + _channels(ctx, res) + _data(ctx, res)
    return sorted(out, key=lambda w: (w["held"] is not None, w["severity"] != "high", -(w["money_minor"] or 0)))


def record(ctx, warnings: list) -> list:
    """Keep first-seen dates; resolve warnings that no longer apply. Returns the stored rows."""
    period, now = ctx.today.strftime("%Y-%m"), repo.now_iso()
    keys = set()
    for w in warnings:
        keys.add(w["key"])
        q = {"key": w["key"], "period": period, "view": ctx.view}
        old = repo.find_one(ctx.tenant_id, "fd_warnings", q)
        patch = {**w, **q, "active": True, "last_seen": now, "resolved_at": None, "is_demo": ctx.is_demo}
        if not old or not old.get("active"):
            patch["first_seen"] = now
            patch["alerted_at"] = None
        repo.update(ctx.tenant_id, "fd_warnings", q, patch, upsert=True)
    for old in repo.find(ctx.tenant_id, "fd_warnings", {"period": period, "view": ctx.view, "active": True}):
        if old["key"] not in keys:
            repo.update(ctx.tenant_id, "fd_warnings", {"key": old["key"], "period": period, "view": ctx.view},
                        {"active": False, "resolved_at": now})
    rows = repo.find(ctx.tenant_id, "fd_warnings", {"period": period, "view": ctx.view, "active": True})
    order = {w["key"]: i for i, w in enumerate(warnings)}
    return sorted(rows, key=lambda r: order.get(r["key"], 999))


def pending_alerts(tenant_id: str, period: str, view: str) -> list:
    return [w for w in repo.find(tenant_id, "fd_warnings", {"period": period, "view": view, "active": True})
            if not w.get("held") and not w.get("alerted_at")]


def mark_alerted(tenant_id: str, rows: list, period: str, view: str) -> None:
    for w in rows:
        repo.update(tenant_id, "fd_warnings", {"key": w["key"], "period": period, "view": view},
                    {"alerted_at": repo.now_iso()})
