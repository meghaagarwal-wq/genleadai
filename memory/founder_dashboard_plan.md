# Founder dashboard — plan additions from the mockup (ARIA_founder_dashboard_spec.md)

Status: Phase 1 NOT approved. Waiting for "approve 1A".

## Added to the plan
- Today: "What would close the gap" line (Python: open deals due this month that, at full value, lift forecast above target).
- Today: tab badge = count of open decisions.
- Decisions-needing-you: 5 kinds — deal waiting on reply, deal gone quiet, late invoice, new hot lead (existing ARIA ICP score), delivery late. Each carries money at stake + drafted email -> approval queue.
- Deal activity data: fd_deal_activities (last email in/out, meeting, proposal sent/opened) from CRM engagements; needed for "waited 2 days", "no follow-up since", "no activity 7 days".
- Deal next_step field (CRM next step / next activity date) for "discovery calls with no next step".
- Lead qualification: qualified flag + ICP-fit reason per lead, so "5% of Meta leads qualify" is computed, not written.
- Stuck-deal insights as rules: first follow-up delay after proposal; win rate followed-up-within-3-days vs later (quarter); per-channel qualify rate; open deals with no next step.
- Non-ad channel costs: fd_channel_costs (month, channel, amount, note) by CSV/manual entry for LinkedIn outreach, email outreach, referrals.
- Channel table: leads, deals won, revenue, spend, return, plus Unknown row.
- Budget slider: excludes channels without buyable spend (referrals) unless founder marks them scalable.
- What-if paste box: session-only, labelled "What-if, not saved", never written to fd_* or snapshots.
- Pipeline table: Deal, Stage, Value, Chance, Likely value, Expected; totals computed from unrounded minor units.
- Funnel by stage reached this month: Leads, Qualified, Proposal sent, Won.
- Sources: update frequency per metric shown from real sync schedule.
- Email report sections: Revenue and forecast, Actions waiting, Return by channel, Pipeline, Cash team and delivery.

## Mockup number checks
- Channel revenue sums to 34.2 L, revenue is 48.2 L: missing Unknown 14.0 L.
- Meta return shown as 0.67 and 0.7x: one rounding rule (2 dp under 1, 1 dp otherwise).
- Likely value rows display-sum to 26.5 L vs total 26.4 L (Fennel 4.75 shown 4.8): show footnote or more precision.
- Runway uses Dec partial month (avg 9.0 L); spec says last 3 complete months.
- Budget move +4.6 L is Meta -> LinkedIn; correct under the half-return assumption.

## Conflicts needing a decision
- Revenue B2B: spec = won date; mockup = signed agreement.
- Refresh: spec = every 6 h; mockup = hourly / 15 min / morning.
- Cash "bank feed" and workload "project tool": no connector in spec.
- Proposal opens / reply waiting: needs CRM engagement or email tracking.
- Mockup has no Decisions tab; spec does.

## Journey tab (1A, B2B + hybrid only, NOT built)
Reuse: routes/touchpoints.py (map), routes/touchpoint_engine.py (per-lead rows, tick, pause/resume/cancel), TouchpointMap.js + JourneyFlowchart.jsx (Flowchart view), pt_tasks (pietential.py) for human tasks.
Gaps found in existing engine:
- Reply pause only wired for WhatsApp webhook; email replies (inbound_reply._process_inbound) do not pause.
- "No"/unsubscribe: STOP only opts out a phone; no email opt-out; negative keyword only cancels if configured. Need lead-level stop for every channel.
- LinkedIn/call steps create aria_alerts and are marked "sent". Need pt_tasks + status task_created.
- WhatsApp gate passes leads without a consent flag. Journey needs consent_whatsapp is True.
- Engine email gate requires opted_in, which blocks B2B email. Use can_send_email for email.
- Engine sends autonomously; founder rules say outward customer messages need approval.
- Existing "Pipeline" view is a kanban of steps per channel, not accounts.
New: Accounts board (journey_stage on fd journey state, never CRM stage), stop_all_channels(), task creation, reply pause for email.

## User answers (2026-12-26)
1. B2B revenue = won date; "no signed agreement" is a flag.
2. Ads + CRM hourly; nightly re-read of last 30 days.
3. Founder-dashboard B2B/hybrid journeys: every email + WhatsApp waits for approval. Existing and B2C journeys unchanged.
4. WhatsApp consent everywhere: consent_whatsapp true OR messaged us first on WhatsApp OR stored opt-in record covering WhatsApp; opt-out always wins. Show leads-that-would-stop by workspace and WAIT for yes before enabling for existing journeys.
5. Reply pauses whole company (CRM company or business email domain; never free-mail domains). Ignore out-of-office. "No" stops that person on all channels; colleagues stay paused until reviewed.
6. HubSpot first in 1B.
Corrections: ₹14.0 L = "Existing customers" row, separate from "Unknown"; channels + existing + unknown = total. Hide late-invoice and late-delivery decisions until Phase 3. Deal activity from CSV in 1A; missing = "not tracked".
Split: 1A-1 (data model, calc, checks, CSV import, Today/Channels/Pipeline/Sources) then STOP; 1A-2 (5 journey engine fixes + tests, then Journey tab) then STOP.


## Status
- 1A-1 DONE 2026-12-28 (commits a6d86e1 checkpoint, 4161773 fixes). Waiting for 'approve 1A-2'.
