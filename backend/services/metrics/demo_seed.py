"""Sample data for the demo workspace only (is_demo=True, source='demo'). Never used in real workspaces."""
from __future__ import annotations

from datetime import date, timedelta

from services.metrics import repository as repo
from services.metrics.tz import month_period

DEMO_TENANT = "ten_demo"
L = 100_000 * 100  # one lakh in paise
WON = [("linkedin_outreach", 3, 42 * L // 10), ("referral", 2, 41 * L // 10), ("google_paid", 2, 32 * L // 10),
       ("email_outreach", 2, 29 * L // 10), ("meta_paid", 1, 12 * L // 10)]
LEADS = {"linkedin_outreach": (42, 12), "referral": (9, 6), "google_paid": (61, 14), "email_outreach": (38, 9),
         "meta_paid": (74, 4)}
OPEN = [("Kestrel Logistics", "Negotiation", 80 * L // 10, 0.8, 0, "Send revised payment terms"),
        ("Auralis Health", "Proposal", 60 * L // 10, 0.5, 0, "Follow up on proposal"),
        ("Tarn Energy", "Negotiation", 110 * L // 10, 0.8, 9, "Legal review call"),
        ("Fennel Foods", "Proposal", 95 * L // 10, 0.5, 14, "Pricing walkthrough"),
        ("Quillstone Legal", "Discovery", 55 * L // 10, 0.2, 22, ""),
        ("Brightloom Textiles", "Discovery", 120 * L // 10, 0.2, 28, "")]


def seed(today: date) -> dict:
    t = DEMO_TENANT
    p = month_period(today)
    first, month_end = date.fromisoformat(p["from"]), date.fromisoformat(p["month_end"])
    days = max(1, today.day)
    base = {"source": "demo", "is_demo": True, "currency": "INR"}
    leads, deals, hist = [], [], []
    n = 0
    for ch, (count, qualified) in LEADS.items():
        for i in range(count):
            n += 1
            leads.append({**base, "source_id": f"lead_{ch}_{i}", "email": f"person{n}@company-{n}.example",
                          "phone": None, "name": f"Contact {n}", "created_date": (first + timedelta(days=i % days)).isoformat(),
                          "channel": ch, "qualified": i < qualified})
    for i in range(22):  # repeat Meta submissions: same people, counted once
        leads.append({**base, "source_id": f"lead_meta_repeat_{i}", "email": leads[[x["channel"] for x in leads].index("meta_paid") + i]["email"],
                      "created_date": today.isoformat(), "channel": "meta_paid", "qualified": False})
    devika = next(x for x in leads if x["channel"] == "linkedin_outreach")
    devika.update({"name": "Devika Rao", "email": "devika@orrinfreight.example", "icp_score": 91,
                   "created_date": (today - timedelta(days=min(2, today.day - 1))).isoformat()})
    k = 0
    for ch, count, value in WON:
        for i in range(count):
            k += 1
            lead = [x for x in leads if x["channel"] == ch][i + 1]
            lead["created_date"] = first.isoformat()
            won = (first + timedelta(days=(k * 2) % days)).isoformat()
            deals.append({**base, "source_id": f"won_{k}", "name": f"Company {chr(64 + k)}", "company": f"Company {chr(64 + k)}",
                          "stage": "Won", "status": "won", "value_minor": value, "probability": 1.0, "won_date": won,
                          "lead_email": lead["email"], "deal_type": "new", "signed_agreement": k != 4, "next_step": None})
    for i, value in enumerate((90 * L // 10, 50 * L // 10)):
        deals.append({**base, "source_id": f"renewal_{i}", "name": f"Renewal {i + 1}", "company": f"Existing customer {i + 1}",
                      "stage": "Won", "status": "won", "value_minor": value, "probability": 1.0, "deal_type": "renewal",
                      "won_date": (first + timedelta(days=i * 3 % days)).isoformat(), "signed_agreement": True})
    for i, (name, stage, value, prob, after, nxt) in enumerate(OPEN):
        exp = month_end if after == 0 else month_end + timedelta(days=after)
        deals.append({**base, "source_id": f"open_{i}", "name": name, "company": name, "stage": stage, "status": "open",
                      "value_minor": value, "probability": prob, "probability_given": True,
                      "expected_close": exp.isoformat(), "next_step": nxt or None, "deal_type": "new"})
    for stage, count in (("qualified", 45), ("proposal", 19)):
        for i in range(count):
            hist.append({**base, "deal_id": f"funnel_{stage}_{i}", "new_stage": stage,
                         "changed_at": (first + timedelta(days=i % days)).isoformat(),
                         "changed_date": (first + timedelta(days=i % days)).isoformat()})
    for d in deals[:10]:
        hist.append({**base, "deal_id": d["source_id"], "new_stage": "won", "changed_at": d["won_date"],
                     "changed_date": d["won_date"]})
    acts = [{**base, "source_id": "act_kestrel", "deal_id": "open_0", "type": "email", "direction": "inbound",
             "date": (today - timedelta(days=2)).isoformat()},
            {**base, "source_id": "act_auralis", "deal_id": "open_1", "type": "proposal_sent", "direction": "outbound",
             "date": (today - timedelta(days=8)).isoformat()}]
    ads = []
    for ch, total in (("google_paid", 24 * L // 10), ("meta_paid", 18 * L // 10)):
        per = total // days
        for i in range(days):
            amt = per if i < days - 1 else total - per * (days - 1)
            ads.append({**base, "date": (first + timedelta(days=i)).isoformat(), "channel": ch, "campaign": f"{ch}|Always on",
                        "spend_minor": amt, "source_id": f"{ch}_{i}"})
    costs = [{**base, "source_id": f"cost_{ch}", "date": first.isoformat(), "channel": ch, "amount_minor": amt}
             for ch, amt in (("linkedin_outreach", 11 * L // 10), ("referral", 2 * L // 10), ("email_outreach", 6 * L // 10))]
    month = today.strftime("%Y-%m")
    for name, docs in (("fd_leads", leads), ("fd_deals", deals), ("fd_deal_stage_history", hist), ("fd_deal_activities", acts),
                       ("fd_ad_spend_daily", ads), ("fd_channel_costs", costs)):
        repo.upsert_many(t, name, docs)
    repo.upsert_many(t, "fd_targets", [{**base, "month": month, "metric": "revenue", "amount_minor": 60 * L}])
    repo.upsert_many(t, "fd_source_totals", [
        {**base, "metric": "leads", "source": "Meta Ads", "period": month, "count": 96, "amount_minor": None,
         "reason": "22 were repeat submissions with the same email or phone."},
        {**base, "metric": "revenue", "source": "Sample CRM", "period": month, "amount_minor": 482 * L // 10,
         "reason": "One deal is marked won without a signed agreement; ARIA counts it by won date and flags it."}])
    repo.insert(t, "fd_sync_runs", {"id": f"demo_{today.isoformat()}", "source": "Sample data", "kind": "csv",
                                   "started": repo.now_iso(), "finished": repo.now_iso(), "records_read": len(leads) + len(deals),
                                   "result": "ok", "error": None})
    repo.save_settings(t, {"reporting_currency": "INR", "timezone": "Asia/Kolkata", "timezone_confirmed": True, "enabled": True})
    return {"leads": len(leads), "deals": len(deals)}
