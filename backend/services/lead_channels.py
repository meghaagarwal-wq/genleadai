"""Lead channel helpers.

register_channel_touch: idempotent `$addToSet` of a touched channel (iter158).
normalize_channel: the one shared mapping from raw ad tags to a channel name.
"""
from __future__ import annotations

from typing import Optional
from urllib.parse import urlparse

from deps import db

_pt_leads_col = db["pt_leads"]
_leads_col = db["leads"]

# Exact (lowercased, trimmed) utm_source values -> platform. Anything else is unknown.
SOURCE_ALIASES = {
    "meta": {"meta", "fb", "facebook", "facebook.com", "m.facebook.com", "ig", "instagram",
             "instagram.com", "messenger", "audience_network", "fb_ads", "facebook_ads", "meta_ads", "ig_ads"},
    "google": {"google", "google.com", "adwords", "google_ads", "googleads", "gads", "google-ads"},
    "youtube": {"youtube", "youtube.com", "yt"},
    "bing": {"bing", "microsoft", "bing_ads", "microsoft_ads"},
    "linkedin": {"linkedin", "linkedin.com", "li", "lnkd", "lnkd.in", "linkedin_ads"},
    "twitter": {"twitter", "x", "x.com", "t.co", "twitter.com"},
    "email": {"email", "newsletter", "mailchimp", "e-mail", "brevo", "klaviyo", "sendgrid", "hubspot_email"},
    "whatsapp": {"whatsapp", "wa", "wa.me"},
}
# Sources that name an ad product are paid even without utm_medium.
PAID_SOURCES = {"adwords", "google_ads", "googleads", "gads", "google-ads", "fb_ads", "facebook_ads", "meta_ads",
                "ig_ads", "linkedin_ads", "bing_ads", "microsoft_ads"}
_SOURCE_LOOKUP = {alias: platform for platform, aliases in SOURCE_ALIASES.items() for alias in aliases}

PAID_MEDIUMS = {"cpc", "ppc", "paid", "paid_social", "paidsocial", "paid-social", "paid_search",
                "paid-search", "paidsearch", "cpm", "cpa", "cpv", "display", "ads", "ad", "sem", "banner", "retargeting"}
ORGANIC_MEDIUMS = {"organic", "social", "organic_social", "organic-social", "post", "bio", "story",
                   "referral", "profile", "seo", "newsletter", "email"}

# Referrer hostnames (suffix match) -> platform, used only when there is no utm_source.
_REFERRER_PLATFORMS = {
    "google.": "google", "bing.com": "bing", "facebook.com": "meta", "instagram.com": "meta",
    "linkedin.com": "linkedin", "lnkd.in": "linkedin", "t.co": "twitter", "x.com": "twitter",
    "twitter.com": "twitter", "youtube.com": "youtube",
}
_SEARCH_PLATFORMS = {"google", "bing"}


def _clean(v: Optional[str]) -> str:
    return (v or "").strip().lower()


def _referrer_platform(referrer: Optional[str]) -> Optional[str]:
    host = _clean(urlparse(referrer).hostname if referrer and "//" in referrer else referrer)
    if not host:
        return None
    host = host[4:] if host.startswith("www.") else host
    for needle, platform in _REFERRER_PLATFORMS.items():
        if host == needle or host.endswith("." + needle) or (needle.endswith(".") and host.startswith(needle)):
            return platform
    return None


def normalize_channel(utm_source: Optional[str] = None, utm_medium: Optional[str] = None,
                      gclid: Optional[str] = None, fbclid: Optional[str] = None,
                      referrer: Optional[str] = None, gbraid: Optional[str] = None,
                      wbraid: Optional[str] = None, msclkid: Optional[str] = None) -> dict:
    """Return {"channel", "platform", "paid", "rule"} from raw ad tags.

    channel is "<platform>_paid", "<platform>_organic", "<platform>_unknown"
    (platform clear, paid/unpaid not), or "unknown". Never guesses.
    fbclid is added to organic Facebook/Instagram links too, so it marks the
    platform but not paid. gclid/gbraid/wbraid/msclkid are only added to ad clicks.
    """
    src, med = _clean(utm_source), _clean(utm_medium)
    platform, rule = None, None
    if src:
        platform = _SOURCE_LOOKUP.get(src)
        rule = "utm_source" if platform else "utm_source_unrecognised"
    elif gclid or gbraid or wbraid:
        platform, rule = "google", "gclid"
    elif msclkid:
        platform, rule = "bing", "msclkid"
    elif fbclid:
        platform, rule = "meta", "fbclid"
    else:
        platform = _referrer_platform(referrer)
        rule = "referrer" if platform else "no_evidence"

    if not platform:
        return {"channel": "unknown", "platform": None, "paid": None, "rule": rule}

    paid = None
    if med in PAID_MEDIUMS:
        paid = True
    elif med in ORGANIC_MEDIUMS:
        paid = False
    elif src in PAID_SOURCES:
        paid = True
    elif (gclid or gbraid or wbraid) and platform in ("google", "youtube"):
        paid = True
    elif msclkid and platform == "bing":
        paid = True
    elif not src and not med and rule == "referrer" and platform in _SEARCH_PLATFORMS:
        paid = False  # plain search-engine referral without click id = organic search
    if platform in ("email", "whatsapp") and paid is None:
        paid = False  # these are owned channels, never bought media
    suffix = "paid" if paid is True else "organic" if paid is False else "unknown"
    return {"channel": f"{platform}_{suffix}", "platform": platform, "paid": paid, "rule": rule}


def register_channel_touch(tenant_id: str, lead_id: Optional[str], channel: Optional[str]) -> None:
    """Append `channel` to the lead's `source_channels` array (dedup'd).
    No-op when any of the three args is falsy. Updates BOTH pt_leads and
    legacy leads collection so the demo dashboards remain consistent."""
    if not tenant_id or not lead_id or not channel:
        return
    ch = str(channel).strip().lower()
    if not ch:
        return
    query = {"tenant_id": tenant_id, "id": lead_id}
    update = {"$addToSet": {"source_channels": ch}}
    _pt_leads_col.update_one(query, update)
    _leads_col.update_one(query, update)
