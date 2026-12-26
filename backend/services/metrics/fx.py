"""Currency conversion from stored daily rates. Rate source is pluggable (CSV only in 1A)."""
from __future__ import annotations

from typing import Optional

from services.metrics import repository as repo


class CsvRateSource:
    """Rates imported by CSV into fd_fx_rates: 1 base = rate quote. A feed can replace this later."""

    name = "CSV upload"

    def rate_on_or_before(self, tenant_id: str, base: str, quote: str, date: str) -> Optional[dict]:
        return repo.find_one(tenant_id, "fd_fx_rates", {"base": base, "quote": quote, "date": {"$lte": date}},
                             sort=[("date", -1)])


RATE_SOURCE = CsvRateSource()


def convert_totals(tenant_id: str, totals: dict, target: str, as_of: str) -> dict:
    """Combine per-currency minor totals into one currency only when every rate exists.

    Returns {"minor": int|None, "rates": [...], "by_currency": totals, "missing": [...]}.
    """
    if not totals:
        return {"minor": 0, "rates": [], "by_currency": {}, "missing": []}
    total, rates, missing = 0, [], []
    for cur, minor in totals.items():
        if cur == target:
            total += minor
            continue
        r = RATE_SOURCE.rate_on_or_before(tenant_id, cur, target, as_of)
        if not r:
            missing.append(cur)
            continue
        total += int(round(minor * float(r["rate"])))
        rates.append({"base": cur, "quote": target, "rate": r["rate"], "date": r["date"], "source": RATE_SOURCE.name})
    return {"minor": None if missing else total, "rates": rates, "by_currency": totals, "missing": missing}
