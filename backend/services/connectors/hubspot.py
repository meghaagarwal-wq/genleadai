"""HubSpot, read-only: deals, their stage history, contact email and company name. Never writes to HubSpot."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import httpx

from security.encryption import decrypt
from services.metrics import repository as repo
from services.metrics.money import to_minor

BASE = "https://api.hubapi.com"
SOURCE, SOURCE_NAME = "hubspot", "HubSpot"
PROPS = ["dealname", "amount", "dealstage", "pipeline", "hs_deal_stage_probability", "hs_is_closed", "hs_is_closed_won",
         "closedate", "createdate", "hs_lastmodifieddate", "deal_currency_code", "dealtype", "hs_next_step",
         "notes_last_updated"]
OVERLAP_MS = 5 * 60 * 1000
SEARCH_CAP = 10000


class HubSpotError(Exception):
    """Safe, user-facing message. Never contains the token."""


class Client:
    def __init__(self, token: str, transport: Optional[httpx.AsyncBaseTransport] = None):
        self._c = httpx.AsyncClient(base_url=BASE, timeout=30, transport=transport,
                                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        await self._c.aclose()

    async def req(self, method: str, path: str, **kw) -> dict:
        for attempt in range(4):
            try:
                r = await self._c.request(method, path, **kw)
            except httpx.HTTPError:
                if attempt == 3:
                    raise HubSpotError("Could not reach HubSpot. ARIA will try again at the next sync.")
                await asyncio.sleep(2 ** attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                if attempt == 3:
                    raise HubSpotError("HubSpot is busy or unavailable. ARIA will try again at the next sync.")
                await asyncio.sleep(float(r.headers.get("Retry-After") or 2 ** attempt))
                continue
            if r.status_code == 401:
                raise HubSpotError("HubSpot rejected the access token. Paste a new one.")
            if r.status_code == 403:
                raise HubSpotError("The HubSpot token is missing a read permission (deals, contacts or companies).")
            if r.status_code >= 400:
                raise HubSpotError(f"HubSpot returned an error ({r.status_code}).")
            return r.json()
        raise HubSpotError("HubSpot sync failed.")

    async def validate(self) -> None:
        for obj in ("deals", "contacts", "companies"):
            await self.req("GET", f"/crm/v3/objects/{obj}", params={"limit": 1})

    async def stage_catalog(self) -> dict:
        out = {}
        for p in (await self.req("GET", "/crm/v3/pipelines/deals")).get("results", []):
            for s in p.get("stages", []):
                out[(str(p["id"]), str(s["id"]))] = s.get("label") or str(s["id"])
                out.setdefault(("*", str(s["id"])), s.get("label") or str(s["id"]))
        return out

    async def list_ids(self, archived: bool = False, max_pages: int = 500) -> list:
        ids, after = [], None
        for _ in range(max_pages):
            params = {"limit": 100, "archived": str(archived).lower()}
            if after:
                params["after"] = after
            page = await self.req("GET", "/crm/v3/objects/deals", params=params)
            ids += [str(x["id"]) for x in page.get("results", [])]
            after = ((page.get("paging") or {}).get("next") or {}).get("after")
            if not after:
                break
        return ids

    async def changed_since(self, since_ms: int) -> list:
        ids, after = [], None
        while True:
            body = {"filterGroups": [{"filters": [{"propertyName": "hs_lastmodifieddate", "operator": "GTE",
                                                   "value": str(since_ms)}]}],
                    "properties": ["hs_lastmodifieddate"], "sorts": ["hs_lastmodifieddate"], "limit": 200}
            if after:
                body["after"] = after
            page = await self.req("POST", "/crm/v3/objects/deals/search", json=body)
            ids += [str(x["id"]) for x in page.get("results", [])]
            after = ((page.get("paging") or {}).get("next") or {}).get("after")
            if not after:
                return ids
            if len(ids) >= SEARCH_CAP:
                return await self.list_ids()
            await asyncio.sleep(0.25)  # search allows ~5 requests per second

    async def batch(self, obj: str, ids: list, props: list, history: bool = False) -> list:
        out = []
        size = 50 if history else 100
        for i in range(0, len(ids), size):
            body = {"inputs": [{"id": x} for x in ids[i:i + size]], "properties": props}
            if history:
                body["propertiesWithHistory"] = ["dealstage"]
            out += (await self.req("POST", f"/crm/v3/objects/{obj}/batch/read", json=body)).get("results", [])
        return out

    async def assoc(self, to: str, ids: list) -> dict:
        found: dict = {}
        for i in range(0, len(ids), 1000):
            data = await self.req("POST", f"/crm/v4/associations/deals/{to}/batch/read",
                                  json={"inputs": [{"id": x} for x in ids[i:i + 1000]]})
            for item in data.get("results", []):
                found.setdefault(str(item["from"]["id"]), []).extend(str(t["toObjectId"]) for t in item.get("to", []))
        return found

    async def fetch(self, ids: list) -> dict:
        ids = list(dict.fromkeys(ids))
        if not ids:
            return {"deals": [], "catalog": {}, "contacts": {}, "companies": {}, "deal_contacts": {}, "deal_companies": {}}
        catalog = await self.stage_catalog()
        deals = await self.batch("deals", ids, PROPS, history=True)
        dc, dco = await self.assoc("contacts", ids), await self.assoc("companies", ids)
        cids = list(dict.fromkeys(x for v in dc.values() for x in v))
        coids = list(dict.fromkeys(x for v in dco.values() for x in v))
        contacts = {str(c["id"]): c.get("properties") or {} for c in
                    await self.batch("contacts", cids, ["email", "firstname", "lastname", "phone"])}
        companies = {str(c["id"]): c.get("properties") or {} for c in await self.batch("companies", coids, ["name"])}
        return {"deals": deals, "catalog": catalog, "contacts": contacts, "companies": companies,
                "deal_contacts": dc, "deal_companies": dco}


def _ms(iso: Optional[str]) -> Optional[int]:
    if not iso:
        return None
    try:
        return int(datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return int(iso) if str(iso).isdigit() else None


def _local(iso: Optional[str], tz: str) -> Optional[str]:
    ms = _ms(iso)
    return datetime.fromtimestamp(ms / 1000, ZoneInfo(tz)).date().isoformat() if ms is not None else None


def _utc(iso: Optional[str]) -> Optional[str]:
    ms = _ms(iso)
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat() if ms is not None else None


def map_all(raw: dict, tz: str, currency: str) -> dict:
    """HubSpot records -> fd_deals / fd_deal_stage_history / fd_deal_activities rows. Deals without an amount are skipped."""
    cat = raw["catalog"]
    deals, hist, acts, skipped = [], [], [], []
    for d in raw["deals"]:
        p, did = d.get("properties") or {}, str(d["id"])
        label = lambda sid: cat.get((str(p.get("pipeline")), str(sid))) or cat.get(("*", str(sid))) or str(sid)  # noqa: E731
        amount = to_minor(p.get("amount"))
        if amount is None:
            skipped.append(p.get("dealname") or did)
            continue
        won = str(p.get("hs_is_closed_won")).lower() == "true"
        closed = str(p.get("hs_is_closed")).lower() == "true"
        status = "won" if won else "lost" if closed else "open"
        prob = p.get("hs_deal_stage_probability")
        try:
            prob = max(0.0, min(1.0, float(prob))) if prob not in (None, "") else None
        except ValueError:
            prob = None
        contact = next((raw["contacts"].get(c) for c in raw["deal_contacts"].get(did, []) if raw["contacts"].get(c)), {})
        company = next((raw["companies"].get(c) for c in raw["deal_companies"].get(did, []) if raw["companies"].get(c)), {})
        name = " ".join(x for x in (contact.get("firstname"), contact.get("lastname")) if x) or None
        deals.append({"source": SOURCE, "source_id": did, "name": p.get("dealname") or f"Deal {did}",
                      "company": company.get("name"), "stage": label(p.get("dealstage")), "status": status,
                      "value_minor": amount, "currency": (p.get("deal_currency_code") or currency).upper(),
                      "probability": 1.0 if won else 0.0 if closed else (prob if prob is not None else 0.0),
                      "probability_given": prob is not None or closed,
                      "expected_close": _local(p.get("closedate"), tz) if status == "open" else None,
                      "won_at": _utc(p.get("closedate")) if won else None,
                      "lead_email": (contact.get("email") or "").lower() or None, "lead_phone": contact.get("phone"),
                      "contact_name": name, "channel": None,
                      "deal_type": "existing" if p.get("dealtype") == "existingbusiness" else "new",
                      "signed_agreement": None, "next_step": p.get("hs_next_step"), "segment": "b2b",
                      "source_updated_at": _utc(p.get("hs_lastmodifieddate")), "is_demo": False})
        changes = sorted((d.get("propertiesWithHistory") or {}).get("dealstage") or [], key=lambda h: _ms(h.get("timestamp")) or 0)
        prev = None
        for h in changes:
            at = _utc(h.get("timestamp"))
            if not at:
                continue
            new = label(h.get("value"))
            hist.append({"source": SOURCE, "deal_id": did, "old_stage": prev, "new_stage": new.lower(),
                         "changed_at": at, "is_demo": False})
            prev = new
        last = _utc(p.get("notes_last_updated"))
        if last:
            acts.append({"source": SOURCE, "source_id": f"{did}:last_activity", "deal_id": did, "type": "last activity",
                         "at": last, "direction": None, "is_demo": False})
    return {"deals": deals, "hist": hist, "acts": acts, "skipped": skipped}


def connection(tenant_id: str) -> Optional[dict]:
    return repo.find_one(tenant_id, "fd_connections", {"provider": SOURCE})


async def run_sync(tenant_id: str, mode: str = "incremental", transport=None) -> dict:
    """mode: full (first sync), incremental (hourly, since last change), reread (nightly, last 30 days + deletions)."""
    conn = connection(tenant_id)
    if not conn:
        raise HubSpotError("HubSpot is not connected.")
    s = repo.get_settings(tenant_id)
    from deps import db
    tenant = db["tenants"].find_one({"id": tenant_id}, {"_id": 0, "currency": 1}) or {}
    tz, cur = s["timezone"], s["reporting_currency"] or tenant.get("currency") or "USD"
    started = datetime.now(timezone.utc)
    run = {"id": f"run_hs_{started.timestamp()}", "source": SOURCE_NAME, "kind": "connector", "mode": mode,
           "started": started.isoformat()}
    try:
        async with Client(decrypt(conn["token_enc"]), transport) as c:
            if mode == "full" or not conn.get("high_water_ms"):
                ids = await c.list_ids()
            elif mode == "reread":
                ids = await c.changed_since(int((started - timedelta(days=30)).timestamp() * 1000))
            else:
                ids = await c.changed_since(int(conn["high_water_ms"]) - OVERLAP_MS)
            raw = await c.fetch(ids)
            removed = await c.list_ids(archived=True, max_pages=50) if mode in ("full", "reread") else []
    except HubSpotError as e:
        repo.insert(tenant_id, "fd_sync_runs", {**run, "finished": repo.now_iso(), "result": "error", "error": str(e)})
        repo.update(tenant_id, "fd_connections", {"provider": SOURCE}, {"last_error": str(e), "last_attempt_at": repo.now_iso()})
        return {"ok": False, "error": str(e)}
    mapped = map_all(raw, tz, cur)
    repo.upsert_many(tenant_id, "fd_deals", mapped["deals"])
    repo.upsert_many(tenant_id, "fd_deal_stage_history", mapped["hist"])
    repo.upsert_many(tenant_id, "fd_deal_activities", mapped["acts"])
    gone = [i for i in removed if i not in set(ids)]
    if gone:
        repo.update_many(tenant_id, "fd_deals", {"source": SOURCE, "source_id": {"$in": gone}},
                         {"status": "removed", "removed_at": repo.now_iso()})
    marks = [_ms(d.get("source_updated_at")) for d in mapped["deals"]]
    patch = {"high_water_ms": max([m for m in marks if m] + [int(conn.get("high_water_ms") or 0)]) or int(started.timestamp() * 1000),
             "last_sync_at": repo.now_iso(), "last_error": None, "last_attempt_at": repo.now_iso()}
    if mode in ("full", "reread"):
        patch["last_reread_date"] = datetime.now(ZoneInfo(tz)).date().isoformat()
    repo.update(tenant_id, "fd_connections", {"provider": SOURCE}, patch)
    out = {"records_read": len(ids), "deals_saved": len(mapped["deals"]), "skipped_no_amount": len(mapped["skipped"]),
           "removed": len(gone)}
    repo.insert(tenant_id, "fd_sync_runs", {**run, **out, "finished": repo.now_iso(), "result": "ok", "error": None})
    return {"ok": True, **out}


def due(conn: dict, tz: str, now: Optional[datetime] = None) -> Optional[str]:
    """Hourly refresh; a 30-day reread once a night after 02:00 workspace time."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(ZoneInfo(tz))
    if local.hour >= 2 and conn.get("last_reread_date") != local.date().isoformat():
        return "reread"
    last = conn.get("last_attempt_at") or conn.get("last_sync_at")
    if not last or now - datetime.fromisoformat(last.replace("Z", "+00:00")) >= timedelta(minutes=60):
        return "incremental"
    return None
