"""Money as whole minor units + currency code. Never floats for stored amounts."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Optional

SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "AUD": "A$", "CAD": "C$", "SGD": "S$", "AED": "AED "}


def to_minor(value) -> Optional[int]:
    """'₹1,20,000.50' / '120000' / 1200.5 -> 12000050 (two-decimal currencies)."""
    if value is None:
        return None
    s = str(value).strip()
    for ch in ("₹", "$", "€", "£", ",", " ", "\u00a0"):
        s = s.replace(ch, "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    m = int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return -m if neg else m


def _round1(x: Decimal) -> str:
    return str(x.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def fmt(minor: Optional[int], currency: str) -> Optional[str]:
    """Display string. INR uses lakh (L) / crore (Cr); others K / M."""
    if minor is None:
        return None
    sym = SYMBOLS.get(currency, f"{currency} ")
    neg = "-" if minor < 0 else ""
    major = Decimal(abs(minor)) / 100
    if currency == "INR":
        if major >= Decimal("10000000"):
            return f"{neg}{sym}{(major / Decimal('10000000')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)} Cr"
        if major >= Decimal("100000"):
            return f"{neg}{sym}{_round1(major / Decimal('100000'))} L"
        return f"{neg}{sym}{_indian_group(int(major.quantize(Decimal('1'), rounding=ROUND_HALF_UP)))}"
    if major >= Decimal("1000000"):
        return f"{neg}{sym}{_round1(major / Decimal('1000000'))}M"
    if major >= Decimal("10000"):
        return f"{neg}{sym}{_round1(major / Decimal('1000'))}K"
    return f"{neg}{sym}{int(major.quantize(Decimal('1'), rounding=ROUND_HALF_UP)):,}"


def _indian_group(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def sum_by_currency(items, amount_key: str = "amount_minor", currency_key: str = "currency") -> dict:
    out: dict = {}
    for it in items:
        amt = it.get(amount_key)
        if amt is None:
            continue
        cur = it.get(currency_key) or "UNKNOWN"
        out[cur] = out.get(cur, 0) + int(amt)
    return out


def money(minor: Optional[int], currency: str) -> dict:
    return {"minor": minor, "currency": currency, "display": fmt(minor, currency)}


def ratio_display(x: Optional[float]) -> Optional[str]:
    """One rounding rule: two decimals below 1, one decimal from 1 up."""
    if x is None:
        return None
    q = Decimal("0.01") if x < 1 else Decimal("0.1")
    return f"{Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP)}×"
