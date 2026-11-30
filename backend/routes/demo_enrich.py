"""Iter173 — Site enrichment for the public ARIA demo personalisation flow.

Endpoint: `GET /api/enrich?domain=example.com`

Fetches the target site's `<title>`, `<meta description>`, `og:image`, and a
short keyword list (from meta keywords / title / description). Also parses
JSON-LD `Organization` blocks (iter174) — highest-quality signal for well-
marked sites. Everything has a 3-second timeout. On any failure — DNS, TLS,
HTTP error, timeout — we return a graceful fallback derived from the domain
so the demo never shows an error to a prospect.

Results are cached in MongoDB (`demo_enrichment` collection) for 24h so
repeat demos of the same company are instant.

Auth: none (public — this endpoint powers the /aria-demo landing overlay).
Safety: constrained to http(s) URLs, private/localhost hosts rejected,
response body capped at 512 KB before parsing.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

import secrets

import requests
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.util import get_remote_address

from deps import db
from .demo_profile import PROFILE_VERSION, build_profile, generic_profile, sanitize

router = APIRouter(prefix="/api", tags=["demo-enrich"])

_enrich_col = db["demo_enrichment"]

_TIMEOUT       = 3.0
_MAX_BYTES     = 512 * 1024
_UA            = "AriaDemoBot/1.0 (+https://aria.emergentagent.com)"
_CACHE_HOURS   = 24 * 30
_KW_STOP       = set(
    "the a an and or but of for to in on with by from at as is are be we you our your "
    "this that these those it its their they them who whom what which when where why how "
    "if then so than more most all any every some no not up down out over under new "
    "using use used using site page home about services products contact"
    .split()
)

_limiter = Limiter(key_func=get_remote_address)


# ─── helpers ───────────────────────────────────────────────────────────
def _normalise_domain(raw: str) -> Optional[str]:
    """Accept 'example.com', 'https://example.com/path', 'linkedin.com/company/x'."""
    if not raw or len(raw) > 253:
        return None
    raw = raw.strip().lower()
    # Strip protocol + www + trailing path/qs/hash.
    raw = re.sub(r"^https?://", "", raw)
    raw = re.sub(r"^www\.", "", raw)
    raw = raw.split("/")[0].split("?")[0].split("#")[0]
    # domain regex — TLD >= 2 chars
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+", raw):
        return None
    return raw


def _is_public_host(host: str) -> bool:
    """SSRF guard — reject private/loopback/link-local/multicast targets."""
    try:
        infos = socket.getaddrinfo(host, None)
    except Exception:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False
        except Exception:
            return False
    return True


def _title_case_from_domain(domain: str) -> str:
    """example-co.com → 'Example Co'"""
    root = domain.split(".")[0]
    words = re.split(r"[-_]+", root)
    return " ".join(w.capitalize() for w in words if w) or root.capitalize()


def _extract_meta(html: str) -> dict:
    """Very small, dependency-free HTML meta parser. Not a full parser —
    good enough for <title>, common <meta name=…>, and <meta property=og:…>."""
    def _first(pattern: str, flags: int = re.I | re.S) -> Optional[str]:
        m = re.search(pattern, html, flags)
        if not m:
            return None
        val = m.group(1).strip()
        # Strip HTML entities minimally
        val = val.replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"')
        return val or None

    title = _first(r"<title[^>]*>(.*?)</title>")
    og_title = _first(r'<meta[^>]+property=["\']og:title["\'][^>]*content=["\']([^"\']+)["\']')
    og_desc  = _first(r'<meta[^>]+property=["\']og:description["\'][^>]*content=["\']([^"\']+)["\']')
    og_image = _first(r'<meta[^>]+property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']')
    meta_desc = _first(r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']+)["\']')
    meta_kw   = _first(r'<meta[^>]+name=["\']keywords["\'][^>]*content=["\']([^"\']+)["\']')

    # iter174 — JSON-LD Organization / WebSite (highest-quality signal)
    ld_org = _extract_jsonld_org(html)

    return {
        "title":        og_title or title,
        "description":  og_desc  or meta_desc,
        "og_image":     og_image,
        "keywords_raw": meta_kw,
        "ld_org":       ld_org,
    }


def _extract_jsonld_org(html: str) -> Optional[dict]:
    """Find the first JSON-LD block with @type Organization / Corporation /
    LocalBusiness / WebSite and return its useful fields.

    Robust to lists (`@graph`), nested arrays, and malformed JSON — we
    never throw, we just return None.
    """
    if not html:
        return None
    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html, re.I | re.S,
    ):
        raw = m.group(1).strip()
        # Some sites wrap in HTML comments or leave trailing commas — normalise a bit
        raw = re.sub(r"^<!--|-->$", "", raw).strip()
        try:
            data = json.loads(raw)
        except Exception:
            continue
        for candidate in _walk_ld(data):
            t = candidate.get("@type")
            types = t if isinstance(t, list) else [t] if t else []
            if not any(x in {"Organization", "Corporation", "LocalBusiness", "WebSite", "OnlineBusiness"} for x in types):
                continue
            name = candidate.get("name") or candidate.get("legalName")
            desc = candidate.get("description") or candidate.get("slogan")
            logo = candidate.get("logo")
            if isinstance(logo, dict):
                logo = logo.get("url")
            if isinstance(name, str) and 2 <= len(name) <= 80:
                return {
                    "name":        name.strip(),
                    "description": (desc if isinstance(desc, str) else None),
                    "logo":        (logo if isinstance(logo, str) and logo.startswith("http") else None),
                }
    return None


def _walk_ld(node):
    """Yield every dict inside a JSON-LD payload (handles @graph + arrays)."""
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk_ld(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_ld(v)


def _derive_keywords(meta: dict, fallback_text: str) -> list[str]:
    """Prefer explicit meta keywords; otherwise mine title + description."""
    if meta.get("keywords_raw"):
        parts = [p.strip().lower() for p in meta["keywords_raw"].split(",")]
        parts = [p for p in parts if p and 2 < len(p) < 40]
        if parts:
            return parts[:12]
    text = " ".join(filter(None, [meta.get("title"), meta.get("description"), fallback_text]))
    if not text:
        return []
    words = re.findall(r"[A-Za-z][A-Za-z-]{2,}", text.lower())
    freq: dict[str, int] = {}
    for w in words:
        if w in _KW_STOP or len(w) > 40:
            continue
        freq[w] = freq.get(w, 0) + 1
    ranked = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))
    return [w for w, _ in ranked[:12]]


def _clean_tagline(desc: Optional[str], title: Optional[str]) -> Optional[str]:
    text = (desc or title or "").strip()
    if not text:
        return None
    # Trim brand suffix like "Foo – The best CRM" → "The best CRM"
    for sep in ("—", "–", " | ", " - "):
        if sep in text:
            parts = [p.strip() for p in text.split(sep) if p.strip()]
            if len(parts) >= 2 and 8 <= len(parts[-1]) <= 140:
                text = parts[-1]
                break
    return text[:140] or None


def _mode_hint(keywords: list[str]) -> Optional[str]:
    kw = " ".join(keywords or [])
    if any(w in kw for w in ("shop", "cart", "skincare", "fashion", "store", "beauty", "apparel")):
        return "b2c"
    return "b2b"


def _fallback(domain: str) -> dict:
    name = _title_case_from_domain(domain)
    return {
        "domain":       domain,
        "companyName":  name,
        "tagline":      None,
        "logoUrl":      None,
        "keywords":     [],
        "source":       "fallback",
        "cached":       False,
        "fetchedAt":    datetime.now(timezone.utc).isoformat(),
    }


# ─── endpoint ──────────────────────────────────────────────────────────
@router.get("/enrich")
def enrich(domain: str = Query(..., min_length=3, max_length=253)):
    """Return a personalisation payload for the demo dashboard.

    Never raises to the client — always returns a usable JSON dict.
    """
    norm = _normalise_domain(domain)
    if not norm:
        return _fallback(domain.strip().lower()[:64])

    # ── cache hit? ───────────────────────────────────────────────────
    try:
        cached = _enrich_col.find_one({"_id": norm})
        if cached and (cached.get("profile") or {}).get("version") == PROFILE_VERSION \
                and (cached.get("profile") or {}).get("source") == "llm":
            fetched = cached.get("fetchedAt")
            if fetched:
                try:
                    ts = datetime.fromisoformat(fetched.replace("Z", "+00:00"))
                    if datetime.now(timezone.utc) - ts < timedelta(hours=_CACHE_HOURS):
                        out = {k: v for k, v in cached.items() if k != "_id"}
                        out["cached"] = True
                        return out
                except Exception:
                    pass
    except Exception:
        pass

    # ── fresh fetch (SSRF-guarded, capped, timed out) ────────────────
    if not _is_public_host(norm):
        out = _fallback(norm)
        out["profile"] = generic_profile(out["companyName"], norm)
        return out

    html = ""
    resolved_url = f"https://{norm}"
    try:
        resp = requests.get(
            resolved_url,
            headers={"User-Agent": _UA, "Accept": "text/html,application/xhtml+xml"},
            timeout=_TIMEOUT,
            allow_redirects=True,
            stream=True,
        )
        # cap body to _MAX_BYTES
        chunks = []
        total = 0
        for chunk in resp.iter_content(chunk_size=32 * 1024, decode_unicode=False):
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total >= _MAX_BYTES:
                break
        raw = b"".join(chunks)
        html = raw.decode(resp.encoding or "utf-8", errors="replace")
    except Exception:
        html = ""

    meta = _extract_meta(html) if html else {}
    ld = meta.get("ld_org") or {}

    company_name = None
    # iter174 — JSON-LD Organization wins over <title> when present.
    if ld.get("name") and 2 <= len(ld["name"]) <= 80:
        company_name = ld["name"]
    t = ""
    if not company_name and meta.get("title"):
        # Strip common "Home | Foo" / "Foo — About" noise
        t = meta["title"]
        for sep in (" | ", " — ", " – ", " - ", " :: "):
            if sep in t:
                t = t.split(sep, 1)[0].strip()
                break
    if not company_name and (t and 2 <= len(t) <= 60 and t.lower() not in {"home", "welcome", "index"}
            and any(c.isalnum() for c in t) and len(re.sub(r'[^A-Za-z0-9]', '', t)) >= 3):
        company_name = t

    if not company_name:
        company_name = _title_case_from_domain(norm)

    tagline    = _clean_tagline(ld.get("description") or meta.get("description"), meta.get("title"))
    og_image   = ld.get("logo") or meta.get("og_image")
    if og_image and og_image.startswith("//"):
        og_image = "https:" + og_image
    elif og_image and og_image.startswith("/"):
        og_image = f"https://{norm}{og_image}"
    logo_url   = og_image or (f"https://www.google.com/s2/favicons?domain={norm}&sz=128" if html else None)
    keywords   = _derive_keywords(meta, fallback_text=norm.replace(".", " "))

    payload = {
        "domain":       norm,
        "companyName":  company_name,
        "tagline":      tagline,
        "logoUrl":      logo_url,
        "keywords":     keywords,
        "source":       "live",
        "cached":       False,
        "fetchedAt":    datetime.now(timezone.utc).isoformat(),
    }

    # iter178 — attach a company profile (LLM) so the demo can generate
    # company-specific drafts, signals, products, personas. Never fatal.
    try:
        if not html:
            raise ValueError("site unreachable — no content to profile")
        profile = build_profile(
            company_name=company_name,
            domain=norm,
            title=meta.get("title"),
            description=meta.get("description"),
            body_text=re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(
                r"<(script|style)[^>]*>.*?</\1>", " ", html or "", flags=re.S | re.I)))[:6000],
        )
    except Exception:
        profile = None
    payload["profile"] = profile or generic_profile(company_name, norm, _mode_hint(keywords))

    # ── best-effort cache write ─────────────────────────────────────
    try:
        _enrich_col.update_one(
            {"_id": norm},
            {"$set": {**payload, "_id": norm}},
            upsert=True,
        )
    except Exception:
        pass

    return payload


# ─── prospect-edited profiles (shareable via ?profile=<id>) ────────────
_edits_col = db["demo_profile_edits"]
try:
    _edits_col.create_index("created_at", expireAfterSeconds=180 * 24 * 3600)
except Exception:
    pass


class ProfileEdit(BaseModel):
    domain: str = Field(..., min_length=3, max_length=253)
    profile: dict


@router.post("/enrich/profile")
def save_profile_edit(body: ProfileEdit):
    norm = _normalise_domain(body.domain)
    if not norm:
        raise HTTPException(status_code=400, detail="Invalid domain")
    if len(json.dumps(body.profile)) > 20000:
        raise HTTPException(status_code=413, detail="Profile too large")
    name = str(body.profile.get("name") or norm.split(".")[0].title())[:60]
    clean = sanitize(body.profile, name, norm, source="edited")
    edit_id = secrets.token_urlsafe(6)
    _edits_col.insert_one({"_id": edit_id, "domain": norm, "profile": clean,
                           "created_at": datetime.now(timezone.utc)})
    return {"id": edit_id, "profile": clean}


@router.get("/enrich/profile/{edit_id}")
def get_profile_edit(edit_id: str):
    doc = _edits_col.find_one({"_id": edit_id[:32]})
    if not doc:
        raise HTTPException(status_code=404, detail="Profile not found")
    return {"id": str(doc["_id"]), "domain": doc["domain"], "profile": doc["profile"]}
