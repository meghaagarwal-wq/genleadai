"""LLM-powered company profile for /aria-demo personalisation."""
from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

from emergentintegrations.llm.chat import LlmChat, UserMessage

PROFILE_VERSION = 4
PROFILE_MODEL = "gpt-4.1"

_SYSTEM = """You are a B2B sales-intelligence analyst. From a company's homepage
content you produce a STRICT JSON profile used to generate realistic sample
sales content about THAT company. Return only JSON, no prose, no markdown.
Rules:
- business_model is exactly "b2b", "b2c" or "hybrid" (sells to both).
- Everything must be specific to this company's real products and buyers.
- People are plausible fictional names, culturally diverse; never use the
  company name as a person. contacts are BUYERS at fictional target accounts
  (for b2c: individual customers, company = their city).
- team are the company's own sellers who sign outreach.
- Strings under 160 chars. Numbers are plain integers in USD."""

_SCHEMA = """{
 "name": str, "summary": str (one sentence: what they sell to whom),
 "industry": str (lowercase-hyphenated, specific), "industry_label": str (2-4 words, human),
 "business_model": "b2b"|"b2c"|"hybrid",
 "products": [4 x {"name": str, "description": str, "price": int (typical price per deal/order USD)}],
 "personas": [3 x str (buyer job titles, or customer types for b2c)],
 "contacts": [6 x {"name": str, "role": str, "company": str}],
 "accounts": [6 x str (fictional target account names; reuse contacts' companies first)],
 "team": [3 x {"name": str, "role": str}] (e.g. Account Executive, Founder, Customer Success),
 "pain_points": [3 x str (lowercase noun phrases, buyer pains this company solves, e.g. "slow onboarding of new site staff")],
 "competitor_types": [2 x str],
 "value_prop": str, "proof_point": str (lowercase verb phrase completing the sentence 'one customer ...', e.g. "cut onboarding time 40% in one quarter"),
 "trigger_events": [4 x str (industry buying signals, e.g. "opened a new distribution centre")],
 "automation_flows": [5 x str (names of sales/marketing automations this company would run)],
 "buyer_noun": str (plural, e.g. "safety leaders"), "unit_noun": str (plural, e.g. "sites", "orders"),
 "acv": int (typical deal/order value USD), "cycle_days": int (median days lead→close)
}"""


def build_profile(company_name: str, domain: str, title: Optional[str],
                  description: Optional[str], body_text: Optional[str]) -> Optional[dict]:
    api_key = os.environ.get("EMERGENT_LLM_KEY")
    if not api_key:
        return None
    prompt = (f"Company: {company_name}\nDomain: {domain}\nTitle: {title or '-'}\n"
              f"Meta description: {description or '-'}\nPage text:\n{(body_text or '')[:4000]}\n\n"
              f"If the page text is empty, infer from the domain name. Return JSON with schema:\n{_SCHEMA}")
    try:
        chat = LlmChat(api_key=api_key, session_id=f"profile-{domain}-v{PROFILE_VERSION}",
                       system_message=_SYSTEM).with_model("openai", PROFILE_MODEL)
        text = asyncio.run(chat.send_message(UserMessage(text=prompt)))
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    except Exception:
        return None
    return sanitize(data, company_name, domain, source="llm")


def _s(v, default="", n=160):
    return v.strip()[:n] if isinstance(v, str) and v.strip() else default


def _strs(v, k, fallback):
    out = [_s(x) for x in v if _s(x)] if isinstance(v, list) else []
    return (out + fallback)[:k] if len(out) < k else out[:k]


def _int(v, default, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except Exception:
        return default


def sanitize(d: dict, company_name: str, domain: str, source: str) -> dict:
    bm = _s(d.get("business_model"), "b2b").lower()
    bm = bm if bm in {"b2b", "b2c", "hybrid"} else "b2b"
    acv_default = {"b2c": 90, "b2b": 36000, "hybrid": 4800}[bm]
    acv = _int(d.get("acv"), acv_default, 10, 5_000_000)

    products = []
    for p in d.get("products") or []:
        if isinstance(p, dict) and _s(p.get("name")):
            products.append({"name": _s(p["name"], n=60), "description": _s(p.get("description")),
                             "price": _int(p.get("price"), acv, 5, 10_000_000)})
    if not products:
        products = [{"name": f"{company_name} {s}", "description": "", "price": int(acv * m)}
                    for s, m in (("Core", 1), ("Pro", 1.6), ("Starter", 0.5), ("Services", 0.4))]

    contacts = []
    for c in d.get("contacts") or []:
        if isinstance(c, dict) and _s(c.get("name")):
            contacts.append({"name": _s(c["name"], n=40), "role": _s(c.get("role"), "Buyer", 60),
                             "company": _s(c.get("company"), "Target account", 60)})
    generic_people = [("Priya Nair", "Head of Operations", "Meridian Group"),
                      ("Daniel Okafor", "VP Operations", "Harbor & Vale"),
                      ("Sofia Martins", "Director", "Northgate Partners"),
                      ("Kenji Watanabe", "Operations Lead", "Aster Holdings"),
                      ("Amara Lewis", "Procurement Manager", "Bluefield Co"),
                      ("Lucas Brandt", "General Manager", "Crestline Ltd")]
    for n, r, c in generic_people:
        if len(contacts) >= 6:
            break
        contacts.append({"name": n, "role": r, "company": c})

    team = []
    for t in d.get("team") or []:
        if isinstance(t, dict) and _s(t.get("name")):
            team.append({"name": _s(t["name"], n=40), "role": _s(t.get("role"), "Account Executive", 50)})
    for n, r in (("Arjun Mehta", "Account Executive"), ("Leah Carter", "Founder"), ("Marco Silva", "Customer Success")):
        if len(team) >= 3:
            break
        team.append({"name": n, "role": r})

    accounts = _strs(d.get("accounts"), 6, [c["company"] for c in contacts])
    return {
        "version": PROFILE_VERSION,
        "source": source,
        "domain": domain,
        "name": _s(d.get("name"), company_name, 60),
        "summary": _s(d.get("summary"), f"{company_name} — sample profile.", 220),
        "industry": _s(d.get("industry"), f"general-{bm}", 60).lower().replace(" ", "-"),
        "industry_label": _s(d.get("industry_label"), "your market", 40),
        "business_model": bm,
        "products": products[:4],
        "personas": _strs(d.get("personas"), 3, ["Head of Operations", "Director of Finance", "Team Lead"]),
        "contacts": contacts[:6],
        "accounts": accounts,
        "team": team[:3],
        "pain_points": _strs(d.get("pain_points"), 3, ["slow follow-up on warm leads", "unclear pipeline visibility", "high cost per customer"]),
        "competitor_types": _strs(d.get("competitor_types"), 2, ["incumbent category vendors", "in-house / DIY approaches"]),
        "value_prop": _s(d.get("value_prop"), f"{company_name} helps customers get results faster."),
        "proof_point": _s(d.get("proof_point"), "cut time-to-value by a third"),
        "trigger_events": _strs(d.get("trigger_events"), 4, ["announced expansion", "hired a new operations leader", "raised a funding round", "posted a relevant job opening"]),
        "automation_flows": _strs(d.get("automation_flows"), 5, ["New lead → first reply", "Stalled deal nudge", "Post-purchase onboarding", "Renewal pre-work", "Dormant lead wake-up"]),
        "buyer_noun": _s(d.get("buyer_noun"), "buyers", 40),
        "unit_noun": _s(d.get("unit_noun"), "customers", 30),
        "acv": acv,
        "cycle_days": _int(d.get("cycle_days"), {"b2c": 7, "b2b": 64, "hybrid": 30}[bm], 1, 365),
    }


def generic_profile(company_name: str, domain: str, mode_hint: Optional[str] = None) -> dict:
    bm = mode_hint if mode_hint in {"b2b", "b2c", "hybrid"} else "b2b"
    return sanitize({"business_model": bm, "industry": f"general-{bm}"}, company_name, domain, source="generic")
