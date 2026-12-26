"""Lead identity: one person, matched by normalised email, then phone, counted once."""
from __future__ import annotations

import re
from typing import Optional

_DIGITS = re.compile(r"\D")


def norm_email(e: Optional[str]) -> Optional[str]:
    e = (e or "").strip().lower()
    if "@" not in e:
        return None
    local, domain = e.split("@", 1)
    if domain in ("gmail.com", "googlemail.com"):
        local = local.split("+", 1)[0].replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def norm_phone(p: Optional[str]) -> Optional[str]:
    d = _DIGITS.sub("", p or "")
    return d[-10:] if len(d) >= 10 else None


def group_people(records: list) -> list:
    """Union records sharing an email or a phone. Returns list of person groups (lists of records)."""
    parent = list(range(len(records)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict = {}
    for i, r in enumerate(records):
        for key in (("e", norm_email(r.get("email"))), ("p", norm_phone(r.get("phone")))):
            if key[1] is None:
                continue
            if key in seen:
                parent[root(i)] = root(seen[key])
            else:
                seen[key] = i
    groups: dict = {}
    for i, r in enumerate(records):
        groups.setdefault(root(i), []).append(r)
    return list(groups.values())


def person_keys(record: dict) -> set:
    keys = set()
    e, p = norm_email(record.get("email")), norm_phone(record.get("phone"))
    if e:
        keys.add(("e", e))
    if p:
        keys.add(("p", p))
    return keys
