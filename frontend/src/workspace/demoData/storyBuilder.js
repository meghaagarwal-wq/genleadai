// Builds the whole demo dataset from an LLM company profile (no fixed samples).
import { AUTOMATION_FLOWS } from './mockPersonas';

const MODE_LABEL = { b2b: 'B2B', b2c: 'B2C', hybrid: 'Hybrid' };
const DEFAULT_UNIT = { b2c: 120, hybrid: 2400, b2b: 30000 };
const SCEN_MUL = { default: 1, 'just-launched': 0.18, scaling: 1.35, plateaued: 0.92 };
const SCEN_DELTA = { default: 1, 'just-launched': 1.8, scaling: 1.4, plateaued: 0.15 };

export function money(n) {
  const a = Math.abs(n);
  if (a >= 1e6) return `$${(n / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `$${Math.round(n / 1e3)}K`;
  if (a >= 1e3) return `$${(n / 1e3).toFixed(1)}K`;
  return `$${Math.round(n).toLocaleString()}`;
}
const first = (name) => (name || '').split(' ')[0] || 'there';

function seeded(str) {
  let h = 2166136261;
  for (const c of str) h = ((h ^ c.charCodeAt(0)) * 16777619) >>> 0;
  return () => { h = (h * 1664525 + 1013904223) >>> 0; return h / 0x100000000; };
}

function trend(base, drift, spread, rand, n = 30) {
  let v = base;
  return Array.from({ length: n }, (_, i) => {
    v = v * (1 + drift + (rand() - 0.5) * spread);
    return { day: i + 1, label: `Day ${i + 1}`, value: Math.max(0, Math.round(v)) };
  });
}

const DAY = 86400000;
export const fmtDate = (d) => d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
export const fmtDateY = (d) => d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
const daysAgo = (n) => new Date(Date.now() - n * DAY);

// Daily series for the last 30 days whose values sum exactly to `total`.
function dailySeries(total, rand) {
  let w = 1;
  const raw = Array.from({ length: 30 }, () => { w = w * (1.012 + (rand() - 0.5) * 0.22); return w; });
  const s = raw.reduce((a, b) => a + b, 0);
  const vals = raw.map((x) => Math.round((x / s) * total));
  vals[29] += total - vals.reduce((a, b) => a + b, 0);
  return vals.map((value, i) => ({ day: fmtDate(daysAgo(29 - i)), value }));
}

const round = (v, unit) => (unit >= 5000 ? Math.round(v / 1000) * 1000 : Math.round(v));

// One record per named contact; every tab reads from these so the story agrees.
function buildDeals(p, unit, team, mode) {
  const c = p.contacts;
  const b2c = mode === 'b2c';
  const spec = [
    { i: 0, stage: b2c ? 'Abandoned cart' : 'Proposal', x: 1.4, days: b2c ? 2 : 12, lastTouch: b2c ? 2 : 8,
      status: b2c ? 'Cart abandoned' : 'Gone quiet', note: b2c ? 'Left checkout 2 days ago' : 'No reply in 8 days · last 3 emails unopened' },
    { i: 1, stage: b2c ? 'Bulk enquiry' : 'Demo', x: b2c ? 8 : 1.0, days: b2c ? 1 : 6, lastTouch: 1,
      status: b2c ? 'Asked about bulk pricing' : 'Demo tomorrow', note: b2c ? 'Possible team / gift order' : 'Demo booked for tomorrow' },
    { i: 2, stage: b2c ? 'Browsing' : 'Discovery', x: 1.2, days: 3, lastTouch: 0, status: 'High intent',
      note: b2c ? 'Viewed the same product 3× this week' : 'Pricing page 3× this week' },
    { i: 5, stage: b2c ? 'New subscriber' : 'New lead', x: 0.9, days: 1, lastTouch: 1, status: b2c ? 'Joined via referral' : 'Trigger event',
      note: b2c ? 'Referred by an existing customer' : (p.trigger_events[1] || p.trigger_events[0]) },
    { i: 4, stage: b2c ? 'First order' : 'Closed won', x: 1.1, days: 0, lastTouch: 6, status: b2c ? 'Ordered 6 days ago' : 'Won 6 days ago',
      note: 'Sourced by an ARIA sequence' },
    { i: 3, stage: b2c ? 'Repeat customer' : 'Customer', x: b2c ? 3 : 1.2, days: 0, lastTouch: 2,
      status: b2c ? '2 orders from VIP tier' : 'Renews in 74 days', note: b2c ? 'Lifetime orders: 4' : 'Usage up 40% this quarter' },
  ];
  return spec.map((s, k) => ({
    id: `d${k + 1}`, contact: c[s.i], account: c[s.i].company, stage: s.stage,
    value: round(unit * s.x, unit), owner: team[s.i === 3 ? 2 : 0].name, daysInStage: s.days,
    lastTouch: fmtDate(daysAgo(s.lastTouch)), status: s.status, note: s.note,
  }));
}

// Channel templates: [name, group, conversions, roas]
const CHANNELS = {
  b2b: [['LinkedIn Ads', 'Paid', 11, 9], ['Cold Email', 'Outbound', 8, 26], ['Outbound SDR', 'Outbound', 10, 4.2],
        ['Content / SEO', 'Inbound', 6, 8.6], ['Webinars', 'Inbound', 3, 7.2], ['Partners', 'Referral', 5, 23]],
  b2c: [['Meta Ads', 'Paid Social', 934, 4.3], ['Google Ads', 'Search', 645, 4.2], ['TikTok Ads', 'Paid Social', 498, 3.1],
        ['Instagram', 'Organic', 219, 8.8], ['SEO', 'Organic', 263, null], ['Referrals', 'Referral', 152, null]],
  hybrid: [['Meta Ads', 'Direct', 512, 5.9], ['Account SDR', 'Accounts', 46, 12.3], ['Instagram', 'Direct', 268, 13.1],
           ['SEO', 'Direct', 380, null], ['Trade Shows', 'Accounts', 22, 2.4], ['Referrals', 'Accounts', 48, null]],
};

function buildChannels(mode, unit, mul, rand) {
  return CHANNELS[mode].map(([name, group, conv, roas]) => {
    const orders = Math.max(1, Math.round(conv * mul));
    const big = mode === 'hybrid' && group === 'Accounts';
    const revenue = Math.round(orders * unit * (big ? 6 : 1) * (0.85 + rand() * 0.3));
    const spend = roas ? Math.round(revenue / roas) : 0;
    return {
      name, group, orders, revenue, spend,
      roas: roas ? Number((revenue / spend).toFixed(1)) : '∞',
      cac: spend ? Math.round(spend / orders) : 0,
      trend: trend(revenue / 30, 0.01, 0.2, rand),
    };
  });
}

function quartersBack(n) {
  const d = new Date();
  let q = Math.floor(d.getMonth() / 3), y = d.getFullYear();
  const out = [];
  for (let i = 0; i < n; i++) {
    out.unshift(`Q${q + 1} ’${String(y).slice(2)}`);
    q -= 1; if (q < 0) { q = 3; y -= 1; }
  }
  return out;
}

function buildCohorts(mode, rand) {
  const base = { b2b: [97, 94, 92, 90, 88], b2c: [48, 31, 24, 20, 17], hybrid: [66, 52, 44, 39, 35] }[mode];
  return quartersBack(6).map((cohort, r) => {
    const row = { cohort, m0: 100 };
    let prev = 100;
    ['m1', 'm2', 'm3', 'm4', 'm5'].forEach((k, i) => {
      if (i >= 5 - r) { row[k] = null; return; }
      const v = Math.round(base[i] + (rand() - 0.5) * 6 + r * 0.8);
      prev = Math.max(3, Math.min(prev - 1, v));
      row[k] = prev;
    });
    return row;
  });
}

function buildJourney(mode, p, cycle) {
  const prod = p.products[0]?.name || 'core offer';
  const prod2 = p.products[1]?.name || prod;
  const trig = p.trigger_events[0] || 'buying signal';
  const raw = {
    b2b: [['LinkedIn view', 'LinkedIn', 'Awareness'], ['Ad click', 'LinkedIn Ads', 'Awareness'], [`Signal: ${trig}`, 'ARIA', 'Awareness'],
      [`${prod} page visit`, 'Web', 'Consideration'], ['Case study download', 'Web', 'Consideration'], ['Nurture email 1', 'Email', 'Consideration'],
      ['Cold email opened', 'Email', 'Consideration'], ['Cold email reply', 'Email', 'Consideration'], ['Pricing page revisit', 'Web', 'Consideration'],
      ['Discovery call booked', 'ARIA', 'Evaluation'], ['Discovery call', 'Zoom', 'Evaluation'], ['Champion identified', 'ARIA', 'Evaluation'],
      [`${prod} demo`, 'Zoom', 'Evaluation'], ['Multi-thread outreach', 'ARIA', 'Evaluation'], ['Pilot scoped', 'Docs', 'Evaluation'],
      ['Proposal sent', 'Docs', 'Proposal'], ['Security review', 'Docs', 'Proposal'], ['Procurement questions', 'Email', 'Proposal'],
      ['Legal redlines', 'Docs', 'Proposal'], ['Exec alignment', 'ARIA', 'Proposal'], ['Verbal yes', 'ARIA', 'Close'],
      ['Contract sent', 'Docs', 'Close'], ['Contract signed', 'Docs', 'Close'], ['Kickoff call', 'Zoom', 'Onboarding'],
      [`${prod} rollout`, 'System', 'Onboarding'], ['First value milestone', 'ARIA', 'Adoption'], ['Usage review', 'Zoom', 'Adoption'],
      ['Expansion signal', 'ARIA', 'Expansion'], [`${prod2} upsell demo`, 'Zoom', 'Expansion'], ['Expansion signed', 'Docs', 'Expansion'],
      ['Renewal pre-work', 'ARIA', 'Renewal'], ['Case study published', 'ARIA', 'Advocacy']],
    b2c: [['Ad impression', 'Meta Ads', 'Awareness'], ['Ad click', 'Meta Ads', 'Awareness'], ['Landing page', 'Web', 'Consideration'],
      [`${prod} viewed`, 'Web', 'Consideration'], ['Email captured', 'Email', 'Consideration'], ['Welcome email 1', 'Email', 'Consideration'],
      [`${prod2} viewed`, 'Web', 'Consideration'], ['Add-to-cart', 'Web', 'Consideration'], ['Abandoned checkout', 'System', 'Consideration'],
      ['SMS reminder', 'SMS', 'Consideration'], ['Reminder email', 'Email', 'Consideration'], ['Purchase', 'Store', 'Purchase'],
      ['Thank-you email', 'Email', 'Onboarding'], ['Order shipped', 'Store', 'Onboarding'], ['Delivered', 'Store', 'Onboarding'],
      ['Review request', 'Email', 'Onboarding'], ['Review submitted', 'Reviews', 'Advocacy'], ['Refer-a-friend', 'Email', 'Advocacy'],
      ['Reorder nudge', 'Email', 'Repeat'], ['Social post tagged', 'Instagram', 'Advocacy'], ['VIP tier reached', 'Email', 'Loyalty'],
      ['Back-in-stock alert', 'Web', 'Repeat'], ['Restock email', 'Email', 'Repeat'], ['Second purchase', 'Store', 'Repeat'],
      ['Subscribe', 'Store', 'Loyalty'], ['Subscription delivery', 'Store', 'Loyalty'], ['Skip request', 'Store', 'Loyalty'],
      ['Retention save', 'ARIA', 'Loyalty'], ['Birthday offer', 'Email', 'Loyalty'], ['NPS survey', 'Email', 'Loyalty'],
      ['Referral converted', 'ARIA', 'Advocacy'], ['LTV milestone', 'ARIA', 'Loyalty']],
    hybrid: [['Social video view', 'Instagram', 'Awareness'], ['Ad click', 'Meta Ads', 'Awareness'], ['Landing page', 'Web', 'Consideration'],
      [`${prod} sample request`, 'Web', 'Consideration'], ['Sample shipped', 'Store', 'Consideration'], ['Sample delivered', 'Store', 'Consideration'],
      ['Feedback email', 'Email', 'Consideration'], [`Signal: ${trig}`, 'ARIA', 'Consideration'], ['Reply received', 'Email', 'Consideration'],
      ['Discovery call', 'Zoom', 'Evaluation'], ['Quote sent', 'Docs', 'Evaluation'], ['Trial order', 'Store', 'Evaluation'],
      ['Onboarding call', 'Zoom', 'Onboarding'], [`${prod} delivered`, 'Store', 'Onboarding'], ['Team trained', 'ARIA', 'Onboarding'],
      ['First repeat use', 'System', 'Adoption'], ['Scheduled reorder', 'Store', 'Repeat'], ['Reorder nudge', 'Email', 'Repeat'],
      ['Direct subscription', 'Store', 'Loyalty'], ['Subscription delivery', 'Store', 'Loyalty'], ['Review request', 'Email', 'Advocacy'],
      ['Social post tagged', 'Instagram', 'Advocacy'], ['Referral offered', 'Email', 'Advocacy'], ['Referral converted', 'ARIA', 'Advocacy'],
      ['NPS survey', 'Email', 'Loyalty'], [`${prod2} launch email`, 'Email', 'Repeat'], ['Trade-show pickup', 'Events', 'Awareness'],
      ['Account intro', 'ARIA', 'Consideration'], ['Account onboarding', 'System', 'Onboarding'], ['Volume tier upgrade', 'ARIA', 'Expansion'],
      ['Second location', 'Store', 'Expansion'], ['Testimonial recorded', 'ARIA', 'Advocacy']],
  }[mode];
  // Keep each stage's touchpoints contiguous so numbering reads in order.
  const order = [...new Set(raw.map((r) => r[2]))];
  const rows = order.flatMap((st) => raw.filter((r) => r[2] === st));
  const closeIdx = rows.findIndex((r) => r[0] === { b2b: 'Contract signed', b2c: 'Purchase', hybrid: 'Trial order' }[mode]);
  // Post-close spacing shrinks for long cycles so the whole journey stays inside ~17 months.
  const step = Math.max(1, Math.min(cycle * 0.6, (510 - cycle) / (rows.length - 1 - closeIdx)));
  const offs = rows.map((_, i) => (i <= closeIdx ? Math.round((i / closeIdx) * cycle) : Math.round(cycle + (i - closeIdx) * step)));
  const start = daysAgo(offs[offs.length - 1] + 2);
  return rows.map(([name, channel, stage], i) => ({
    idx: i + 1, name, channel, stage, dayOffset: offs[i],
    date: fmtDateY(new Date(start.getTime() + offs[i] * DAY)),
    isClose: i === closeIdx,
  }));
}

function buildSankey(mode, channels) {
  const stages = { b2b: ['MQL', 'SQL', 'Demo', 'Proposal', 'Closed Won'], b2c: ['Visit', 'Add-to-cart', 'Checkout', 'Purchase'],
                   hybrid: ['Lead', 'Trial', 'First Order', 'Repeat'] }[mode];
  const rates = { b2b: [6, 0.38, 0.68, 0.55, 0.57], b2c: [14, 0.42, 0.62, 0.78], hybrid: [8, 0.5, 0.6, 0.62] }[mode];
  const won = channels.reduce((s, c) => s + c.orders, 0);
  const counts = [];
  let v = won;
  for (let i = stages.length - 1; i >= 0; i--) { counts[i] = Math.round(v); if (i > 0) v = v / rates[i]; }
  const nodes = [...new Set(channels.map((c) => c.group))].map((id) => ({ id }))
    .concat(channels.map((c) => ({ id: c.name })), stages.map((id) => ({ id })));
  const links = [];
  channels.forEach((c) => {
    const top = Math.round(c.orders / won * counts[0]);
    links.push({ source: c.group, target: c.name, value: top }, { source: c.name, target: stages[0], value: top });
  });
  for (let i = 1; i < stages.length; i++) links.push({ source: stages[i - 1], target: stages[i], value: counts[i] });
  return { nodes, links, stageCounts: stages.map((s, i) => ({ stage: s, count: counts[i] })) };
}

function buildKpis(mode, ch, unit, cycle, dm, funnel) {
  const rev = ch.reduce((s, c) => s + c.revenue, 0);
  const spend = ch.reduce((s, c) => s + c.spend, 0);
  const orders = ch.reduce((s, c) => s + c.orders, 0);
  const pct = (x) => `${x >= 0 ? '+' : '−'}${Math.abs(Math.round(x * dm))}%`;
  if (mode === 'b2b') {
    const [mql, sql] = funnel.map((f) => f.count);
    const sqlRate = Math.round((sql / mql) * 100);
    const winRate = Math.round((orders / sql) * 100);
    const openOpps = sql - orders;
    return [
      { key: 'arr', label: 'New ARR (Q)', value: money(rev), delta: pct(31), tone: 'up', sub: `${orders} new accounts` },
      { key: 'pipeline', label: 'Qualified pipeline', value: money(openOpps * unit), delta: pct(22), tone: 'up', sub: `${openOpps} open opps` },
      { key: 'sql', label: 'SQL rate', value: `${sqlRate}%`, delta: `+${Math.round(6 * dm)}pt`, tone: 'up', sub: `${sql} of ${mql} MQLs` },
      { key: 'cycle', label: 'Cycle length', value: `${cycle}d`, delta: `−${Math.max(1, Math.round(cycle * 0.12))}d`, tone: 'up', sub: 'median, lead → signed' },
      { key: 'winrate', label: 'Win rate', value: `${winRate}%`, delta: `+${Math.round(4 * dm)}pt`, tone: 'up', sub: `${orders} won of ${sql} SQLs` },
      { key: 'acv', label: 'Avg. contract value', value: money(rev / orders), delta: pct(9), tone: 'up', sub: 'ACV' },
    ];
  }
  if (mode === 'b2c') return [
    { key: 'revenue', label: 'Revenue (30d)', value: money(rev), delta: pct(18), tone: 'up', sub: 'vs prior 30d' },
    { key: 'aov', label: 'Avg. order value', value: money(rev / orders), delta: pct(3), tone: 'up', sub: 'per order' },
    { key: 'roas', label: 'Blended ROAS', value: `${(rev / spend).toFixed(1)}x`, delta: `+${(0.4 * dm).toFixed(1)}x`, tone: 'up', sub: 'across paid' },
    { key: 'cac', label: 'CAC', value: money(spend / orders), delta: '−12%', tone: 'up', sub: 'paid + owned' },
    { key: 'orders', label: 'Orders (30d)', value: orders.toLocaleString(), delta: pct(21), tone: 'up', sub: `${Math.round(orders / 30)}/day avg` },
    { key: 'ltv', label: '90-day LTV', value: money(unit * 2), delta: pct(9), tone: 'up', sub: 'repeat + subs' },
  ];
  const accts = ch.filter((c) => c.group === 'Accounts').reduce((s, c) => s + c.orders, 0);
  return [
    { key: 'revenue', label: 'Revenue (30d)', value: money(rev), delta: pct(14), tone: 'up', sub: 'direct + accounts' },
    { key: 'accts', label: 'Account customers', value: String(accts), delta: `+${Math.round(11 * dm)}`, tone: 'up', sub: 'net new' },
    { key: 'dtc', label: 'Direct orders', value: (orders - accts).toLocaleString(), delta: pct(17), tone: 'up', sub: 'in 30d' },
    { key: 'aov', label: 'Blended AOV', value: money(rev / orders), delta: pct(7), tone: 'up', sub: 'weighted' },
    { key: 'repeat', label: 'Repeat rate', value: '46%', delta: `+${Math.round(4 * dm)}pt`, tone: 'up', sub: '90d window' },
    { key: 'nps', label: 'NPS (rolling)', value: '62', delta: '+8', tone: 'up', sub: 'past quarter' },
  ];
}

const HEALTH = {
  b2b: [['HubSpot', 100, '2m ago', 'Healthy'], ['Salesforce', 96, '4m ago', 'Healthy'], ['Gong', 88, '6m ago', 'Some calls missing'],
        ['Slack', 100, '1m ago', 'Healthy'], ['LinkedIn Ads', 84, '11m ago', 'Refresh recommended'], ['Clearbit', 78, '22m ago', '12% unenriched']],
  b2c: [['Meta Ads', 100, '2m ago', 'Fully connected'], ['Shopify', 100, '1m ago', 'Fully connected'], ['Klaviyo', 92, '4m ago', '3 fields missing'],
        ['Google Ads', 88, '9m ago', 'API rate-limited'], ['GA4', 96, '3m ago', 'Healthy'], ['TikTok Ads', 84, '18m ago', 'Refresh recommended']],
  hybrid: [['Shopify', 100, '1m ago', 'Healthy'], ['Klaviyo', 94, '3m ago', 'Healthy'], ['HubSpot', 88, '6m ago', '2 sequences paused'],
           ['QuickBooks', 82, '12m ago', 'Refresh recommended'], ['Meta Ads', 96, '2m ago', 'Healthy'], ['Google Ads', 76, '18m ago', 'Token expiring']],
};

export function genericProfile(domain, name) {
  return {
    version: 0, source: 'generic', domain, name, business_model: 'b2b',
    summary: `${name} — website unavailable; generic industry profile in use.`,
    industry: 'general-b2b', industry_label: 'your market',
    products: [{ name: `${name} Core`, description: '', price: 36000 }, { name: `${name} Pro`, description: '', price: 58000 },
               { name: `${name} Starter`, description: '', price: 18000 }, { name: 'Implementation services', description: '', price: 12000 }],
    personas: ['Head of Operations', 'Director of Finance', 'Team Lead'],
    contacts: [['Priya Nair', 'Head of Operations', 'Meridian Group'], ['Daniel Okafor', 'VP Operations', 'Harbor & Vale'],
               ['Sofia Martins', 'Director', 'Northgate Partners'], ['Kenji Watanabe', 'Operations Lead', 'Aster Holdings'],
               ['Amara Lewis', 'Procurement Manager', 'Bluefield Co'], ['Lucas Brandt', 'General Manager', 'Crestline Ltd']]
      .map(([n, r, c]) => ({ name: n, role: r, company: c })),
    accounts: ['Meridian Group', 'Harbor & Vale', 'Northgate Partners', 'Aster Holdings', 'Bluefield Co', 'Crestline Ltd'],
    team: [{ name: 'Arjun Mehta', role: 'Account Executive' }, { name: 'Leah Carter', role: 'Founder' }, { name: 'Marco Silva', role: 'Customer Success' }],
    pain_points: ['slow follow-up on warm leads', 'unclear pipeline visibility', 'high cost per customer'],
    competitor_types: ['incumbent category vendors', 'in-house / DIY approaches'],
    value_prop: '', proof_point: 'cut time-to-value by a third',
    trigger_events: ['announced expansion', 'hired a new operations leader', 'raised a funding round', 'posted a relevant job opening'],
    automation_flows: ['New lead → first reply', 'Stalled deal nudge', 'Post-purchase onboarding', 'Renewal pre-work', 'Dormant lead wake-up'],
    buyer_noun: 'buyers', unit_noun: 'customers', acv: 36000, cycle_days: 64,
  };
}

export function buildStory(rawProfile, mode, scenario = 'default') {
  const lc = (s) => (s ? s.charAt(0).toLowerCase() + s.slice(1) : s);
  const p = { ...rawProfile, pain_points: rawProfile.pain_points.map(lc),
              proof_point: lc(rawProfile.proof_point).replace(/\.+$/, '') };
  const rand = seeded(`${p.domain}|${mode}|${scenario}`);
  const native = mode === p.business_model;
  const unit = native ? p.acv : DEFAULT_UNIT[mode];
  const priceScale = native ? 1 : unit / Math.max(1, p.acv);
  const cycle = native ? p.cycle_days : { b2b: 64, b2c: 7, hybrid: 30 }[mode];
  const mul = SCEN_MUL[scenario] || 1;
  const dm = SCEN_DELTA[scenario] || 1;

  const channels = buildChannels(mode, unit, mul, rand);
  const totalRev = channels.reduce((s, c) => s + c.revenue, 0);
  const sankey = buildSankey(mode, channels);
  const kpis = buildKpis(mode, channels, unit, cycle, dm, sankey.stageCounts);
  const deals = buildDeals(p, unit, p.team, mode);
  const byContact = (i) => deals.find((d) => d.contact === p.contacts[i]);
  const dv = { c0: byContact(0).value, c1: byContact(1).value, c2: byContact(2).value, c3: byContact(3).value,
               c4: byContact(4).value, c5: byContact(5).value };
  // For B2B the 30-day chart is a third of the quarter's New ARR.
  const spark30 = mode === 'b2b' ? Math.round(totalRev / 3) : totalRev;

  const weights = [0.38, 0.27, 0.21, 0.14];
  const products = p.products.slice(0, 4).map((pr, i) => {
    const price = Math.max(5, Math.round(pr.price * priceScale));
    const revenue = Math.round(totalRev * (weights[i] || 0.1));
    return { name: pr.name, description: pr.description, units: Math.max(1, Math.round(revenue / price)),
             revenue: money(revenue), revenueNum: revenue, margin: `${74 - i * 5}%` };
  });

  const flowNames = p.automation_flows;
  const automations = flowNames.map((name, i) => {
    const live = i < 4;
    const sent = live ? Math.round((mode === 'b2b' ? 900 : 3000) * mul * (1 - i * 0.18)) : 0;
    return { id: `a${i + 1}`, name, status: live ? 'live' : 'draft', sent,
             opened: live ? `${70 - i * 5}%` : '—', clicked: live ? `${34 - i * 4}%` : '—',
             revenue: live ? money(totalRev * (0.12 - i * 0.02)) : '—' };
  });
  const flowBase = AUTOMATION_FLOWS[mode];

  const ltvCurve = (mode === 'b2b'
    ? [0, 90, 180, 270, 365, 540, 730, 900, 1080].map((day, i) => ({ day, ltv: Math.round(unit * (1 + i * 0.3)) }))
    : [0, 15, 30, 45, 60, 90, 120, 180, 270, 365].map((day, i) => ({ day, ltv: Math.round(unit * (1 + i * 0.18)) })));

  const health = HEALTH[mode];
  const contacts = p.contacts;
  const approvals = buildApprovals(p, mode, unit, dv);
  const persona = {
    key: mode,
    label: MODE_LABEL[mode],
    brand: { name: p.name, tagline: p.summary, currency: 'USD', ticket: unit },
    header: { kpis, revenueSpark: dailySeries(spark30, rand), revenue30: spark30, totalRev },
    sankey,
    channels,
    journey: buildJourney(mode, p, cycle),
    journeyAccount: p.contacts[3],
    cycle,
    automations,
    automationFlow: { ...flowBase, title: flowNames[0] },
    revenue: { cohorts: buildCohorts(mode, rand), ltvCurve, products, cohortUnit: 'quarter' },
    dataHealth: { overall: Math.round(health.reduce((s, h) => s + h[1], 0) / health.length),
                  dials: health.map(([label, h, sync, note]) => ({ label, health: h, sync, note })) },
  };

  // Impact already banked this month (before this visit); grows only on approval.
  const impactBase = { money: round(unit * (mode === 'b2c' ? 9 : 0.6), unit), hours: 6.5, approved: 7, drafts: 19 };

  return {
    persona,
    approvals,
    deals,
    impactBase,
    instinct: buildInstinct(p, mode, dv),
    askAria: buildAskAria(p, mode, channels, unit, dv),
    contacts,
  };
}

function signer(p, i) {
  const t = p.team[i % p.team.length];
  return `— ${first(t.name)}, ${t.role} · ${p.name}`;
}

function buildApprovals(p, mode, unit, dv) {
  const [c0, c1, c2, c3, , c5] = p.contacts;
  const prod = p.products[0]?.name;
  const prod2 = p.products[1]?.name || prod;
  const [pain0, pain1, pain2] = p.pain_points;
  const proof = p.proof_point;
  const ind = p.industry_label.toLowerCase();
  const b2c = mode === 'b2c';
  const to = (c) => (b2c ? `${c.name} · ${c.company}` : `${c.name} · ${c.role} at ${c.company}`);
  return [
    {
      id: 'ap1', tag: b2c ? 'High-intent outreach' : 'Multi-thread outreach', urgency: 'high',
      amount: dv.c2 + dv.c5, hours: 0.8,
      value: `${money(dv.c2 + dv.c5)} ${b2c ? 'potential orders' : 'pipeline'}`,
      title: b2c ? `Drafted personal notes to 2 high-intent shoppers` : `Drafted intros to the ${p.personas[0]} at 2 accounts showing intent`,
      why: b2c ? `${first(c2.name)} viewed ${prod} 3× this week; ${first(c5.name)} just joined via a referral.`
        : `${c2.company} hit your pricing page 3× this week; ${c5.company} ${p.trigger_events[1] || p.trigger_events[0]}.`,
      drafts: [c2, c5].map((c, i) => ({
        to: to(c), channel: i === 1 ? 'LinkedIn' : 'Email',
        subject: i === 1 ? undefined : (b2c ? `${first(c.name)}, a quick tip on ${prod}` : `${c.company} — ${pain0}`),
        body: b2c
          ? `Hi ${first(c.name)} — saw you looking at ${prod}. Happy to help you pick the right one; most people in your spot also love ${prod2}. Reply here and I'll answer personally.\n\n${signer(p, 2)}`
          : `Hi ${first(c.name)} — teams in ${ind} tell us ${pain0} is the hardest part of the job. ${prod} was built for exactly that; one customer ${proof}.\n\nWorth a 20-minute look? Happy to send a 2-page overview first if that's easier.\n\n${signer(p, 0)}`,
      })),
    },
    {
      id: 'ap2', dealId: 'c0', tag: b2c ? 'Cart recovery' : 'Deal-risk save', urgency: 'high', amount: dv.c0, hours: 0.5,
      value: `${money(dv.c0)} ${b2c ? 'recoverable' : 'at risk'}`,
      title: b2c ? `${first(c0.name)} left ${prod2} in the cart — drafted a nudge` : `${c0.name} at ${c0.company} went quiet — drafted a re-engage`,
      why: b2c ? `Cart abandoned 2 days ago. First-time customer.` : `Proposal for ${prod} sent 12 days ago. No reply from ${first(c0.name)} in 8 days.`,
      drafts: [{
        to: to(c0), channel: 'Email',
        subject: b2c ? `We saved your ${prod2}` : `${first(c0.name)} — anything I can unblock?`,
        body: b2c
          ? `Hi ${first(c0.name)} — your ${prod2} is still waiting. We've held it for 48 hours, and shipping is on us if you check out today.\n\n${signer(p, 2)}`
          : `Hi ${first(c0.name)} — I don't want to be another follow-up in your inbox. Two things I can act on today:\n\n  a) If procurement or legal has questions on the ${prod} proposal, I can get answers this week.\n  b) If priorities shifted, just say so and I'll pause things.\n\nEither way I'd rather know than guess.\n\n${signer(p, 0)}`,
      }],
    },
    {
      id: 'ap3', tag: b2c ? 'Bulk enquiry' : 'Call prep', urgency: 'medium', amount: dv.c1, hours: 1.2,
      value: `${money(dv.c1)} ${b2c ? 'order' : 'opportunity'}`,
      title: b2c ? `${first(c1.name)} asked about bulk pricing — drafted a reply` : `Brief ready for tomorrow's demo with ${c1.company}`,
      why: b2c ? `Possible team or gift order for ${prod}.` : `${c1.name} (${c1.role}) attending. Priorities: ${pain1}; ${pain2}.`,
      drafts: [{
        to: b2c ? to(c1) : `Internal brief · ${c1.company}`, channel: b2c ? 'Email' : 'Internal',
        subject: b2c ? `Bulk pricing for ${prod}` : undefined,
        body: b2c
          ? `Hi ${first(c1.name)} — thanks for asking! For 10+ units of ${prod} we can do 15% off and a single delivery date. Want me to put a quote together?\n\n${signer(p, 2)}`
          : `Attending: ${c1.name} (${c1.role})\nAlso loop in: ${p.personas.filter((x) => x !== c1.role).slice(0, 2).join(', ')}\nPriorities: ${pain1} · ${pain2}\nContext: they evaluated ${p.competitor_types[0]} last year and didn't roll it out.\nShow: ${prod} → ${prod2}, tied to their ${pain1}.\nOpener: "What would have needed to be true for the last evaluation to work?"`,
      }],
    },
    {
      id: 'ap4', tag: b2c ? 'Loyalty' : 'Renewal', urgency: 'low', amount: dv.c3, hours: 0.6,
      value: `${money(dv.c3)} ${b2c ? 'lifetime value' : 'renewal'}`,
      title: b2c ? `${first(c3.name)} is 2 orders from VIP — drafted a thank-you` : `${c3.company} renews in 74 days — drafted the pre-conversation`,
      why: b2c ? `4 orders so far, most recently ${prod}.` : `${c3.name} (${c3.role}) — usage up 40% this quarter, good moment for expansion.`,
      drafts: [{
        to: to(c3), channel: 'Email',
        subject: b2c ? 'A small thank-you from us' : `${c3.company} — planning the next 12 months`,
        body: b2c
          ? `Hi ${first(c3.name)} — you've been with us for 4 orders now, so a small thank-you is on its way. No strings.\n\n${signer(p, 2)}`
          : `Hi ${first(c3.name)} — 74 days out from renewal, so we can plan rather than react. Your team's usage of ${prod} is up 40%; I'd love to show what ${prod2} could add. 20 minutes, or a one-pager?\n\n${signer(p, 2)}`,
      }],
    },
  ];
}

function buildInstinct(p, mode, dv) {
  const [c0, c1, c2, c3, c4, c5] = p.contacts;
  const prod = p.products[0]?.name;
  const prod2 = p.products[1]?.name || prod;
  const b2c = mode === 'b2c';
  const t = p.trigger_events;
  return [
    { kind: 'intent', weight: 94, cta: 'Open account brief', title: b2c ? `${first(c2.name)} viewed ${prod} 3× this week` : `${c2.company} visited your pricing page 3× this week`,
      body: b2c ? `Returning visitor from ${c2.company}; added to wishlist yesterday.` : `${c2.name} (${c2.role}) opened pricing twice and shared it internally.`,
      why: [['Pricing / product views', 40], ['Internal share or wishlist', 30], ['ICP fit', 24]] },
    { kind: 'hiring', weight: 87, cta: 'Draft intro', title: b2c ? `${first(c5.name)} joined your list from a referral` : `${c5.company} ${t[1] || t[0]}`,
      body: b2c ? `Referred by ${first(c3.name)} — referral buyers convert 2× higher.` : `Matches the moment ${p.buyer_noun} start evaluating ${prod}. ${p.personas[0]} is the right first contact.`,
      why: [['Trigger event matched', 45], ['Account in ICP', 30], ['No open opportunity', 12]] },
    { kind: 'competitor', weight: 76, cta: 'Update positioning', title: `${p.competitor_types[0]} came up in 2 recent conversations`,
      body: `Both mentioned ${p.pain_points[1]}. Worth sharpening your comparison this week.`, why: [['Mentioned on 2 calls', 46], ['Both in late stage', 30]] },
    { kind: 'cold', weight: 88, cta: 'Draft nudge', title: b2c ? `${first(c0.name)} abandoned a ${money(dv.c0)} cart` : `${c0.name} at ${c0.company} went silent 8 days ago`,
      body: b2c ? `Cart includes ${prod2}. First-time customer.` : `${money(dv.c0)} proposal. Last 3 emails unopened.`,
      why: [['No reply in 8 days', 40], ['Last 3 emails unopened', 30], ['Deal value above median', 18]] },
    { kind: 'success', weight: 95, cta: 'See attribution', title: b2c ? `${first(c4.name)} placed a first order — from an ARIA email` : `${c4.company} closed (${money(dv.c4)}) — sourced from an ARIA sequence`,
      body: `First touch was an ARIA-drafted message 6 days before the ${b2c ? 'order' : 'signature'}.`, why: [['Attributed touches: 4', 55], ['First touch: ARIA sequence', 40]] },
    { kind: 'signal', weight: 90, cta: 'Open brief', title: `Search interest in "${p.industry_label.toLowerCase()}" up 23% this week`,
      body: `Your brand appears alongside the term 41% more than last month.`, why: [['Search volume +23%', 50], ['Brand co-mentions +41%', 40]] },
    { kind: 'intent', weight: 84, cta: b2c ? 'Draft reply' : 'Prep for demo', title: b2c ? `${first(c1.name)} asked about bulk pricing` : `${c1.name} confirmed tomorrow's ${prod} demo`,
      body: b2c ? `Possible gift or team order — worth a personal reply.` : `${c1.company} is adding a second stakeholder to the call.`,
      why: [['Meeting accepted / enquiry sent', 50], ['New stakeholder', 34]] },
    { kind: 'signal', weight: 82, cta: b2c ? 'Draft thank-you' : 'Draft renewal note', title: b2c ? `${first(c3.name)} is 2 orders from VIP tier` : `${c3.company} usage up 40% this quarter`,
      body: b2c ? `A small nudge now usually lands the next order.` : `Renewal in 74 days — expansion opportunity on ${prod2}.`,
      why: [['Usage / order trend', 48], ['Renewal or VIP window', 34]] },
  ];
}

function buildAskAria(p, mode, channels, unit, dv) {
  const paid = channels.filter((c) => c.spend > 0);
  const worst = [...paid].sort((a, b) => b.cac - a.cac)[0];
  const best = [...paid].sort((a, b) => a.cac - b.cac)[0];
  const ratio = Math.max(2, Math.round(worst.cac / Math.max(1, best.cac)));
  const c0 = p.contacts[0], c3 = p.contacts[3];
  const prod = p.products[0]?.name, prod2 = p.products[1]?.name || prod;
  const lead = signer(p, 1);
  const upside = worst.spend * 0.3 * best.roas;
  return {
    channel_waste: {
      headline: `${worst.name} costs ${ratio}× more per customer than ${best.name}`,
      bullets: [`${worst.name}: ${money(worst.spend)} spend, CAC ${money(worst.cac)}.`, `${best.name}: CAC ${money(best.cac)} at ${best.roas}x ROAS.`,
                `Moving 30% of ${worst.name} budget to ${best.name} projects ~${money(upside)} more revenue at the same spend.`],
      action: { tag: 'Budget shift', urgency: 'high', amount: Math.round(upside), hours: 0.3, value: `~${money(upside)} upside`, title: `Shift 30% of ${worst.name} budget to ${best.name}`,
        why: `CAC gap of ${ratio}× between the two channels.`,
        drafts: [{ to: 'Marketing lead', channel: 'Email', subject: 'Budget shift proposal',
          body: `${worst.name} CAC is ${money(worst.cac)} vs ${money(best.cac)} on ${best.name}. Proposal: move 30% of ${worst.name} spend this month and review in 30 days.\n\n${lead}` }] },
    },
    call_today: {
      headline: mode === 'b2c' ? `Reach out to ${c0.name} today — ${money(dv.c0)} cart at risk` : `Call ${c0.name} at ${c0.company} today — ${money(dv.c0)} deal is going cold`,
      bullets: mode === 'b2c' ? [`Cart includes ${prod2}.`, 'Abandoned 2 days ago, first-time buyer.', 'A personal note recovers ~30% of these.']
        : [`${prod} proposal sent 12 days ago.`, `No reply from ${first(c0.name)} in 8 days; last 3 emails unopened.`, 'Likely a priority or approval issue, not price — go direct.'],
      action: { dealId: 'c0', tag: mode === 'b2c' ? 'Cart recovery' : 'Deal-risk save', urgency: 'high', amount: dv.c0, hours: 0.3, value: `${money(dv.c0)} at risk`, title: `Direct outreach to ${c0.name}`,
        why: mode === 'b2c' ? 'Cart abandoned 2 days ago.' : 'Silent 8 days · last 3 emails unopened.',
        drafts: [{ to: `${c0.name} · ${c0.role} at ${c0.company}`, channel: 'Email', subject: `${first(c0.name)} — quick check-in`,
          body: `Hi ${first(c0.name)} — is there anything blocking the ${mode === 'b2c' ? prod2 : prod} decision I can help with this week? If timing changed, that's fine too.\n\n${signer(p, 0)}` }] },
    },
    ltv_lever: {
      headline: mode === 'b2c' ? `Second purchase of ${prod2} is your biggest LTV lever` : `Expanding ${c3.company} onto ${prod2} is your biggest LTV lever`,
      bullets: mode === 'b2c' ? ['Customers who buy twice in 60 days are 3× more likely to subscribe.', `Only 38% reach a second order today.`, `A day-21 reorder nudge adds ~${money(unit * 0.25)} LTV per customer.`]
        : [`${c3.company} (${money(dv.c3)} ARR) usage up 40%; renewal in 74 days.`, 'Accounts that expand before renewal retain at 96% vs 81%.', `Adds ~${money(dv.c3 * 0.5)} ARR with no new acquisition spend.`],
      action: { tag: mode === 'b2c' ? 'Retention' : 'Expansion', urgency: 'medium', amount: mode === 'b2c' ? Math.round(unit * 0.25 * 40) : Math.round(dv.c3 * 0.5), hours: 0.4,
        value: mode === 'b2c' ? `+${money(unit * 0.25)} LTV / customer` : `+${money(dv.c3 * 0.5)} ARR`,
        title: mode === 'b2c' ? 'Turn on day-21 reorder nudge' : `Propose ${prod2} to ${c3.company}`, why: p.pain_points[2],
        drafts: [{ to: mode === 'b2c' ? 'Lifecycle team' : `${c3.name} · ${c3.role}`, channel: 'Email',
          body: mode === 'b2c' ? `Let's switch on the day-21 reorder nudge for every first-time buyer of ${prod}.\n\n${lead}`
            : `Hi ${first(c3.name)} — with usage up 40%, ${prod2} could help with ${p.pain_points[2]}. Open to a 20-minute look before renewal?\n\n${signer(p, 2)}` }] },
    },
  };
}
