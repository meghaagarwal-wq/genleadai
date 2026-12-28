"""Accuracy checks: freshness, source-vs-ARIA totals, odd daily jumps."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Optional

STALE_AFTER = timedelta(hours=24)


def freshness(sync_runs: list, now: Optional[datetime] = None) -> dict:
    """Per source: last good sync time, last result, stale flag. A failed sync keeps the last good figures."""
    now = now or datetime.now(timezone.utc)
    out: dict = {}
    for r in sorted(sync_runs, key=lambda x: x.get("finished") or x.get("started") or ""):
        if r.get("result") == "undone":
            continue
        s = out.setdefault(r["source"], {"source": r["source"], "last_good": None, "last_result": None,
                                         "last_error": None, "kind": r.get("kind", "connector")})
        s["last_result"] = r.get("result")
        if r.get("result") == "ok":
            s["last_good"] = r.get("finished")
            s["last_error"] = None
        else:
            s["last_error"] = r.get("error")
    for s in out.values():
        if s["kind"] == "csv":
            s["stale"] = False  # manual imports carry their import date instead of a schedule
            continue
        good = s["last_good"]
        s["stale"] = (not good) or (now - datetime.fromisoformat(good.replace("Z", "+00:00")) > STALE_AFTER) \
            or s["last_result"] != "ok"
    return out


def reconcile(aria_minor: Optional[int], source_minor: Optional[int], threshold_pct: float) -> dict:
    """Exact metrics: a gap above threshold_pct of the source figure is a mismatch."""
    if aria_minor is None or source_minor is None:
        return {"result": "not_compared", "gap": None, "gap_pct": None}
    gap = aria_minor - source_minor
    base = abs(source_minor) or 1
    pct = abs(gap) / base * 100
    return {"result": "mismatch" if pct > threshold_pct else "match", "gap": gap, "gap_pct": round(pct, 2)}


def odd_jump(daily: list, value: float) -> dict:
    """value vs the median of the previous 28 daily figures: >3x or <1/3 holds alerts until rechecked."""
    window = [v for v in daily[-28:] if v is not None]
    if len(window) < 7:
        return {"odd": False, "median": None, "reason": "not enough history"}
    m = median(window)
    if m <= 0:
        return {"odd": value > 0, "median": m, "reason": "median is zero"}
    odd = value > 3 * m or value < m / 3
    return {"odd": odd, "median": m, "reason": "outside 1/3x–3x of 28-day median" if odd else None}


def status_for(source_names: list, fresh: dict, mismatched: bool, connected: bool) -> tuple:
    """Combine into the metric status + a plain reason (e.g. 'Meta Ads data is from Thursday')."""
    if not connected:
        return "not_connected", None
    if mismatched:
        return "mismatch", "Your tools disagree on this number. See Sources."
    for n in source_names:
        f = fresh.get(n)
        if f and f.get("stale"):
            when = f.get("last_good")
            if when:
                day = datetime.fromisoformat(when.replace("Z", "+00:00")).strftime("%A")
                return "stale", f"{n} data is from {day}"
            return "stale", f"{n} has not synced yet"
    return "ok", None
