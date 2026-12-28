"""Sample data for the demo workspace only (is_demo=True, source='demo'). Never used in real workspaces.

B2B = Northpeak Software, B2C = Marigold Home. Figures follow the approved mockup.
"""
from __future__ import annotations

from datetime import date, timedelta

from services.metrics import repository as repo
from services.metrics.tz import month_period

DEMO_TENANT = "ten_demo"
L = 100_000 * 100  # one lakh in paise

# channel, spend L, leads, wins, revenue L — this month, then the two months before together
B2B_MONTH = [("linkedin_outreach", 1.1, 42, 3, 12.6), ("referral", 0.2, 9, 2, 8.2), ("google_paid", 2.4, 61, 2, 6.4),
             ("email_outreach", 0.6, 38, 2, 5.8), ("meta_paid", 1.8, 74, 1, 1.2)]
B2B_PRIOR = [("linkedin_outreach", 2.1, 76, 6, 23.8), ("referral", 0.3, 22, 5, 19.6), ("google_paid", 5.0, 115, 4, 13.7),
             ("email_outreach", 1.3, 71, 3, 9.1), ("meta_paid", 3.8, 157, 1, 2.2)]
B2C_MONTH = [("meta_paid", 14.2, 1840, 512, 28.4), ("google_paid", 9.6, 1120, 436, 26.2), ("email_outreach", 0.4, 880, 212, 11.6),
             ("meta_organic", 0.9, 640, 148, 7.9), ("influencers", 5.2, 410, 61, 3.1)]
B2C_PRIOR = [("meta_paid", 27.3, 3480, 948, 52.2), ("google_paid", 18.5, 2170, 839, 50.2), ("email_outreach", 0.8, 1630, 406, 22.3),
             ("meta_organic", 1.7, 1230, 283, 14.9), ("influencers", 10.6, 770, 107, 5.6)]
QUALIFIED = {"linkedin_outreach": 12, "referral": 6, "google_paid": 14, "email_outreach": 9, "meta_paid": 4}
OPEN = [("Kestrel Logistics", "Negotiation", 8.0, 0.8, 0, "Send revised payment terms", "Anika Shah"),
        ("Auralis Health", "Proposal", 6.0, 0.5, 0, "Follow up on proposal", "Dr. Mehul Iyer"),
        ("Tarn Energy", "Negotiation", 11.0, 0.8, 9, "Legal review call", "Ravi Menon"),
        ("Fennel Foods", "Proposal", 9.5, 0.5, 14, "Pricing walkthrough", "Leela Nair"),
        ("Quillstone Legal", "Discovery", 5.5, 0.2, 22, "", "Arjun Rao"),
        ("Brightloom Textiles", "Discovery", 12.0, 0.2, 28, "", "Meera Das")]
WAITING = [("Unfinished checkouts", "Last 14 days", 14.5, 0.22, 0), ("Customers due to reorder", "Bought 60 to 90 days ago", 8.8, 0.30, 15),
           ("Bulk and gifting enquiries", "Quotes sent", 6.2, 0.45, 10), ("Back-in-stock waitlist", "Brass lamp", 2.4, 0.60, 20)]


def _split(total_minor: int, n: int) -> list:
    per = total_minor // n
    return [per] * (n - 1) + [total_minor - per * (n - 1)]


def _segment(seg, rows, start: date, days: int, tag: str, leads, sales, ads, costs, hist):
    base = {"source": "demo", "is_demo": True, "currency": "INR", "segment": seg}
    for ch, spend, n_leads, wins, rev in rows:
        mine = []
        for i in range(n_leads):
            d = (start + timedelta(days=i % days)).isoformat()
            q = i < QUALIFIED.get(ch, 0) if seg == "b2b" and tag == "m" else None
            lead = {**base, "source_id": f"{seg}_{tag}_{ch}_{i}", "email": f"{seg}{tag}{ch}{i}@people.example",
                    "name": f"Contact {i + 1}", "created_date": d, "channel": ch, "qualified": q}
            if seg == "b2b" and tag == "m" and ch == "meta_paid" and q is False:
                lead["disqualify_reason"] = "students and job seekers, outside your ideal customer"
            mine.append(lead)
        leads += mine
        for i, amt in enumerate(_split(int(round(rev * L)), wins)):
            buyer = mine[i + 1 if seg == "b2b" and ch == "linkedin_outreach" and tag == "m" else i]
            buyer["created_date"] = start.isoformat()
            when = (start + timedelta(days=min(days - 1, 1 + (i * 3) % days))).isoformat()
            if seg == "b2b":
                k = len(sales) + 1
                sales.append({**base, "source_id": f"won_{tag}_{ch}_{i}", "name": f"Company {k}", "company": f"Company {k}",
                              "stage": "Won", "status": "won", "value_minor": amt, "probability": 1.0, "won_date": when,
                              "lead_email": buyer["email"], "deal_type": "new", "segment": "b2b",
                              "signed_agreement": not (tag == "m" and ch == "email_outreach" and i == 0)})
                if tag == "m":
                    hist.append({**base, "deal_id": f"won_{tag}_{ch}_{i}", "new_stage": "won", "changed_at": when, "changed_date": when})
            else:
                sales.append({**base, "source_id": f"order_{tag}_{ch}_{i}", "kind": "order", "status": "paid",
                              "amount_minor": amt, "date": when, "customer_email": buyer["email"]})
        spend_minor = int(round(spend * L))
        if ch in ("google_paid", "meta_paid"):
            conv = [None] * days
            if seg == "b2c" and tag == "m" and ch == "meta_paid":
                conv = _split(688, days)
            for i, amt in enumerate(_split(spend_minor, days)):
                ads.append({**base, "date": (start + timedelta(days=i)).isoformat(), "channel": ch,
                            "campaign": f"{ch}|{seg} always on", "spend_minor": amt, "platform_conversions": conv[i],
                            "source_id": f"{seg}_{tag}_{ch}_{i}"})
        else:
            costs.append({**base, "source_id": f"cost_{seg}_{tag}_{ch}", "date": start.isoformat(), "channel": ch,
                          "amount_minor": spend_minor})


def seed(today: date) -> dict:
    t = DEMO_TENANT
    from deps import db
    for name in ("fd_leads", "fd_deals", "fd_transactions", "fd_deal_stage_history", "fd_deal_activities",
                 "fd_ad_spend_daily", "fd_channel_costs", "fd_targets", "fd_source_totals"):
        db[name].delete_many({"tenant_id": t, "is_demo": True, "source": "demo"})  # demo tenant only: re-date sample
    db["fd_reconciliations"].delete_many({"tenant_id": t, "is_demo": True})
    db["fd_source_totals"].delete_many({"tenant_id": t, "is_demo": True})
    p = month_period(today)
    first, month_end = date.fromisoformat(p["from"]), date.fromisoformat(p["month_end"])
    prior_start = (first - timedelta(days=1)).replace(day=1) - timedelta(days=1)
    prior_start = prior_start.replace(day=1)
    days = max(1, today.day)
    base = {"source": "demo", "is_demo": True, "currency": "INR"}
    leads, deals, orders, ads, costs, hist = [], [], [], [], [], []
    for seg, m, prior, sink in (("b2b", B2B_MONTH, B2B_PRIOR, deals), ("b2c", B2C_MONTH, B2C_PRIOR, orders)):
        _segment(seg, m, first, days, "m", leads, sink, ads, costs, hist)
        _segment(seg, prior, prior_start, 55, "p", leads, sink, ads, costs, hist)
    meta = [x for x in leads if x["source_id"].startswith("b2b_m_meta_paid_")]
    for i in range(22):  # repeat Meta submissions: same people, counted once
        leads.append({**meta[i], "source_id": f"b2b_m_meta_repeat_{i}", "created_date": today.isoformat()})
    devika = next(x for x in leads if x["source_id"] == "b2b_m_linkedin_outreach_0")
    devika.update({"name": "Devika Rao", "email": "devika@orrinfreight.example", "icp_score": 91,
                   "created_date": (today - timedelta(days=min(2, today.day - 1))).isoformat()})
    for i, value in enumerate((9.0, 5.0)):
        deals.append({**base, "source_id": f"renewal_{i}", "name": f"Renewal {i + 1}", "company": f"Existing customer {i + 1}",
                      "stage": "Won", "status": "won", "value_minor": int(value * L), "probability": 1.0, "segment": "b2b",
                      "deal_type": "renewal", "won_date": (first + timedelta(days=i * 3 % days)).isoformat(),
                      "signed_agreement": True})
    for i, amt in enumerate(_split(int(4.4 * L), 40)):  # repeat B2C buyers: bought before this month
        email = f"returning{i}@people.example"
        orders.append({**base, "source_id": f"order_prev_{i}", "kind": "order", "status": "paid", "amount_minor": 250000,
                       "date": (prior_start - timedelta(days=20)).isoformat(), "customer_email": email})
        orders.append({**base, "source_id": f"order_repeat_{i}", "kind": "order", "status": "paid", "amount_minor": amt,
                       "date": (first + timedelta(days=i % days)).isoformat(), "customer_email": email})
    for i, amt in enumerate(_split(int(4.7 * L), 30)):
        orders.append({**base, "source_id": f"order_cancel_{i}", "kind": "order", "status": "cancelled", "amount_minor": amt,
                       "date": (first + timedelta(days=i % days)).isoformat()})
    for i, (name, stage, value, prob, after, nxt, contact) in enumerate(OPEN):
        exp = month_end if after == 0 else month_end + timedelta(days=after)
        deals.append({**base, "source_id": f"open_{i}", "name": name, "company": name, "stage": stage, "status": "open",
                      "value_minor": int(value * L), "probability": prob, "probability_given": True, "segment": "b2b",
                      "expected_close": exp.isoformat(), "next_step": nxt or None, "deal_type": "new", "contact_name": contact,
                      "lead_email": f"{contact.split()[-1].lower()}@{name.split()[0].lower()}.example"})
    for i, (name, kind, value, prob, after) in enumerate(WAITING):
        deals.append({**base, "source_id": f"waiting_{i}", "name": name, "stage": kind, "status": "open", "segment": "b2c",
                      "value_minor": int(value * L), "probability": prob, "probability_given": True,
                      "expected_close": (month_end + timedelta(days=after)).isoformat()})
    for stage, count in (("qualified", 45), ("proposal", 19)):
        for i in range(count):
            d = (first + timedelta(days=i % days)).isoformat()
            hist.append({**base, "deal_id": f"funnel_{stage}_{i}", "new_stage": stage, "changed_at": d, "changed_date": d})
    ago = lambda n: (today - timedelta(days=n)).isoformat()  # noqa: E731
    acts = [{**base, "source_id": "act_kestrel", "deal_id": "open_0", "type": "email", "direction": "inbound", "date": ago(2)},
            {**base, "source_id": "act_auralis", "deal_id": "open_1", "type": "proposal_sent", "direction": "outbound", "date": ago(8)},
            {**base, "source_id": "act_fennel_p", "deal_id": "open_3", "type": "proposal_sent", "direction": "outbound", "date": ago(15)},
            {**base, "source_id": "act_fennel_f", "deal_id": "open_3", "type": "email", "direction": "outbound", "date": ago(6)}]
    month = today.strftime("%Y-%m")
    for name, docs in (("fd_leads", leads), ("fd_deals", deals), ("fd_transactions", orders), ("fd_deal_stage_history", hist),
                       ("fd_deal_activities", acts), ("fd_ad_spend_daily", ads), ("fd_channel_costs", costs)):
        repo.upsert_many(t, name, docs)
    repo.upsert_many(t, "fd_targets", [{**base, "month": month, "metric": "revenue_b2b", "amount_minor": 60 * L},
                                       {**base, "month": month, "metric": "revenue_b2c", "amount_minor": 90 * L}])
    repo.upsert_many(t, "fd_source_totals", [
        {**base, "metric": "leads", "source": "Meta Ads", "period": month, "count": 96, "amount_minor": None, "segment": "b2b",
         "reason": "22 were repeat submissions with the same email or phone."},
        {**base, "metric": "revenue", "source": "CRM", "period": month, "amount_minor": int(51.4 * L), "segment": "b2b",
         "reason": "One won deal was entered twice in the CRM."},
        {**base, "metric": "revenue", "source": "Online store", "period": month, "amount_minor": int(86.3 * L), "segment": "b2c",
         "reason": "ARIA takes off refunds and cancelled orders."},
        {**base, "metric": "added_to_cart", "source": "Online store", "period": month, "count": 2240, "segment": "b2c"},
        {**base, "metric": "started_checkout", "source": "Online store", "period": month, "count": 1660, "segment": "b2c"}])
    repo.insert(t, "fd_sync_runs", {"id": f"demo_{today.isoformat()}", "source": "Sample data", "kind": "csv",
                                   "started": repo.now_iso(), "finished": repo.now_iso(), "records_read": len(leads),
                                   "result": "ok", "error": None})
    repo.save_settings(t, {"reporting_currency": "INR", "timezone": "Asia/Kolkata", "timezone_confirmed": True, "enabled": True})
    return {"leads": len(leads), "deals": len(deals), "orders": len(orders)}
