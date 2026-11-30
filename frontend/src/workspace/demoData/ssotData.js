// Single source of truth for the generic /aria-demo founder dashboard (sample data only).

export const CURRENCIES = [['USD', '$'], ['INR', '₹'], ['EUR', '€'], ['GBP', '£']];

export function fmtMoney(n, sym) {
  const a = Math.abs(n);
  if (a >= 1e6) return `${sym}${(n / 1e6).toFixed(2)}M`;
  if (a >= 1e4) return `${sym}${Math.round(n / 1e3)}K`;
  if (a >= 1e3) return `${sym}${(n / 1e3).toFixed(1).replace(/\.0$/, '')}K`;
  return `${sym}${Math.round(n).toLocaleString()}`;
}

export const SEG_COLORS = ['#2563EB', '#0D9488', '#EA580C'];
export const OWNERS = [
  { name: 'Alex M.', initials: 'AM', role: 'Account Executive' },
  { name: 'Priya S.', initials: 'PS', role: 'Account Executive' },
  { name: 'Jordan R.', initials: 'JR', role: 'Sales Development' },
];

const DAY = 86400000;
const fmtDate = (d) => d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
const daysAgo = (n) => new Date(Date.now() - n * DAY);
const letters = (i) => (i < 26 ? String.fromCharCode(65 + i) : String.fromCharCode(64 + Math.floor(i / 26)) + String.fromCharCode(65 + (i % 26)));

function seeded(seed) {
  let h = seed >>> 0;
  return () => { h = (h * 1664525 + 1013904223) >>> 0; return h / 0x100000000; };
}
function shuffle(arr, rand) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rand() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
const expand = (counts) => counts.flatMap((c, i) => Array(c).fill(i));

export const MODES = {
  b2b: {
    key: 'b2b',
    L: { lead: 'lead', leads: 'leads', Leads: 'Leads', deal: 'deal', deals: 'deals', Deals: 'Deals', won: 'won', Won: 'Won',
         company: 'Company', meeting: 'Meeting', proposal: 'Proposal', daysToClose: 'Days to close', pipeline: 'Open pipeline' },
    funnelStages: ['New', 'Good fit', 'Qualified', 'Meeting', 'Proposal', 'Negotiation', 'Won'],
    boardStages: ['New', 'Qualified', 'Meeting', 'Proposal', 'Negotiation', 'Won this month'],
    stageTargets: [2, 4, 5, 7, 10],
    stageAvg: [2, 4, 12, 6, 9],
    sources: ['Website', 'LinkedIn', 'Cold email', 'Referrals', 'Events', 'Ads'],
    segments: [
      { name: 'Mid-size', band: '200–1,000 staff', fit: 'Best fit', decides: 'Head of Operations + CFO', avgDeal: 15000, days: 34,
        why: 'Outgrowing spreadsheets; need one view of pipeline before the next funding round.' },
      { name: 'Small business', band: '50–200 staff', fit: 'Good fit', decides: 'Founder or owner', avgDeal: 9000, days: 29,
        why: 'Founder is doing sales alone and wants follow-ups handled.' },
      { name: 'Enterprise', band: '1,000+ staff', fit: 'Stretch', decides: 'VP Sales + Procurement', avgDeal: 32000, days: 72,
        why: 'Interested in pilots but slow security and procurement reviews.' },
    ],
    segDealBase: [12000, 6500, 28000],
    process: [
      ['Capture lead', '2 min', '5 min', 0, 0, 'ARIA', true],
      ['Check fit', '3 h', '4 h', 0, 0, 'ARIA', true],
      ['First reply', '45 min', '1 h', 0, 0, 'Sales Development', true],
      ['Book meeting', '4 days', '3 days', 4, 3, 'Sales Development', true],
      ['Meeting to proposal', '12 days', '5 days', 12, 5, 'Account Executive', false],
      ['Negotiate', '12 days', '12 days', 12, 12, 'Account Executive', false],
      ['Sign & onboard', '10 days', '10 days', 10, 10, 'Customer Success', true],
    ],
    periods: {
      this: { funnel: [142, 94, 51, 32, 14, 8, 4], sources: [38, 34, 26, 22, 12, 10], segs: [68, 54, 20],
              wonSrc: [3, 3, 0, 1], wonSeg: [0, 0, 0, 1], wonVals: [18000, 15000, 14000, 11000], wonDays: [31, 36, 41, 44],
              pipeline: 486000, days: 38 },
      last: { funnel: [131, 86, 47, 30, 13, 8, 4], sources: [35, 31, 24, 20, 11, 10], segs: [63, 50, 18],
              wonSrc: [3, 1, 0, 0], wonSeg: [0, 0, 1, 1], wonVals: [17000, 12000, 9000, 6000], wonDays: [36, 41, 43, 40],
              pipeline: 458000, days: 40 },
    },
    history: { leads: [88, 96, 108, 117, 104, 131, 142], won: [2, 2, 3, 3, 2, 4, 4], wonValue: [22000, 26000, 41000, 39000, 24000, 44000, 58000],
               pipeline: [372000, 390000, 412000, 436000, 421000, 458000, 486000], days: [45, 44, 43, 41, 42, 40, 38] },
    targets: { leads: 150, pipeline: 450000, won: 6, days: 30 },
  },
  b2c: {
    key: 'b2c',
    L: { lead: 'enquiry', leads: 'enquiries', Leads: 'Enquiries', deal: 'sale', deals: 'sales', Deals: 'Sales', won: 'bought', Won: 'Bought',
         company: 'Customer', meeting: 'First call', proposal: 'Quote sent', daysToClose: 'Days to decide', pipeline: 'Open sales value' },
    funnelStages: ['New', 'Good fit', 'Qualified', 'First call', 'Quote sent', 'Deciding', 'Bought'],
    boardStages: ['New', 'Qualified', 'First call', 'Quote sent', 'Deciding', 'Bought this month'],
    stageTargets: [1, 2, 2, 3, 4],
    stageAvg: [1, 2, 5, 3, 4],
    sources: ['Instagram & ads', 'Website & Google', 'WhatsApp', 'Referrals', 'Walk-ins & events', 'Marketplaces'],
    segments: [
      { name: 'Working professionals', band: 'Age 28–40', fit: 'Best fit', decides: 'Themselves, often with a partner', avgDeal: 1900, days: 11,
        why: 'Want a career or lifestyle upgrade and can pay without financing.' },
      { name: 'Small business owners', band: 'Owner-operators', fit: 'Good fit', decides: 'The owner', avgDeal: 1600, days: 13,
        why: 'Need a fast, practical result for their business.' },
      { name: 'Students & early career', band: 'Age 18–27', fit: 'Stretch', decides: 'Parents or guardians', avgDeal: 600, days: 21,
        why: 'Price-sensitive; enquire a lot but often wait for discounts.' },
    ],
    segDealBase: [1500, 1300, 700],
    process: [
      ['Capture enquiry', '1 min', '5 min', 0, 0, 'ARIA', true],
      ['Check fit', '2 h', '4 h', 0, 0, 'ARIA', true],
      ['First reply', '20 min', '30 min', 0, 0, 'Counsellor', true],
      ['Book first call', '1 day', '1 day', 1, 1, 'Counsellor', true],
      ['First call to quote', '5 days', '2 days', 5, 2, 'Counsellor', false],
      ['Deciding', '4 days', '3 days', 4, 3, 'Counsellor', false],
      ['Pay & onboard', '2 days', '1 day', 2, 1, 'Support', true],
    ],
    periods: {
      this: { funnel: [142, 94, 51, 32, 14, 8, 4], sources: [38, 34, 26, 22, 12, 10], segs: [68, 54, 20],
              wonSrc: [3, 0, 0, 1], wonSeg: [0, 0, 0, 1], wonVals: [2200, 1900, 1700, 1400], wonDays: [8, 11, 13, 16],
              pipeline: 64800, days: 12 },
      last: { funnel: [131, 86, 47, 30, 13, 8, 4], sources: [35, 31, 24, 20, 11, 10], segs: [63, 50, 18],
              wonSrc: [0, 3, 1, 1], wonSeg: [0, 0, 1, 1], wonVals: [2100, 1500, 1000, 800], wonDays: [10, 13, 15, 14],
              pipeline: 61000, days: 13 },
    },
    history: { leads: [88, 96, 108, 117, 104, 131, 142], won: [2, 2, 3, 3, 2, 4, 4], wonValue: [2900, 3400, 5200, 5000, 3100, 5400, 7200],
               pipeline: [50000, 52000, 55000, 58000, 56000, 61000, 64800], days: [17, 16, 15, 14, 15, 13, 12] },
    targets: { leads: 150, pipeline: 60000, won: 6, days: 7 },
  },
};

function monthLabels() {
  const out = [];
  const d = new Date();
  for (let i = 6; i >= 0; i--) {
    const m = new Date(d.getFullYear(), d.getMonth() - i, 1);
    out.push(m.toLocaleDateString('en-US', { month: 'short' }));
  }
  return out;
}

// Board share of each funnel stage that is still open today.
const OPEN_SHARE = [0, 0.28, 0.58, 0.667, 1, 1];

export function buildSsot(modeKey, periodKey) {
  const M = MODES[modeKey];
  const P = M.periods[periodKey];
  const rand = seeded(modeKey === 'b2b' ? 7 : 11);
  const nWon = P.funnel[6];
  const isLast = periodKey === 'last';
  const offset = isLast ? 30 : 0;

  // Stage reached per lead: counts from the funnel.
  const reachedCounts = P.funnel.map((c, i) => c - (P.funnel[i + 1] || 0));
  const stagePool = expand(reachedCounts);

  // Won leads get fixed sources/segments so the wins agree everywhere.
  const srcPool = expand(P.sources);
  const segPool = expand(P.segs);
  P.wonSrc.forEach((s) => srcPool.splice(srcPool.indexOf(s), 1));
  P.wonSeg.forEach((s) => segPool.splice(segPool.indexOf(s), 1));
  const srcRest = shuffle(srcPool, rand);
  const segRest = shuffle(segPool, rand);

  const stagesSorted = [...stagePool].sort((a, b) => b - a);
  let wi = 0, ri = 0;
  const leads = stagesSorted.map((stage, i) => {
    const won = stage === 6;
    const source = won ? P.wonSrc[wi] : srcRest[ri];
    const seg = won ? P.wonSeg[wi] : segRest[ri];
    if (won) wi += 1; else ri += 1;
    const created = won ? P.wonDays[wi - 1] + offset : Math.round(2 + rand() * 26) + offset;
    return {
      id: `L${i + 1}`, name: `${M.L.company} ${letters(i)}`, source: M.sources[source], sourceIdx: source,
      segment: M.segments[seg].name, segIdx: seg, stage, stageName: M.funnelStages[stage],
      owner: OWNERS[i % 3], created: fmtDate(daysAgo(created)), createdAgo: created,
    };
  });

  // Board deals: open share of each stage + won.
  const deals = [];
  for (let s = 1; s <= 5; s++) {
    const pool = leads.filter((l) => l.stage === s);
    const nOpen = Math.round(pool.length * OPEN_SHARE[s]);
    pool.slice(0, nOpen).forEach((l, k) => {
      const avg = M.stageAvg[s - 1];
      const days = Math.max(1, Math.round(avg * (0.45 + ((k * 37) % 100) / 90)));
      deals.push({ ...l, col: s - 1, daysInStage: days, value: M.segDealBase[l.segIdx] * (0.7 + rand() * 0.6) });
    });
  }
  // Scale open values so they sum exactly to the pipeline figure.
  const raw = deals.reduce((a, d) => a + d.value, 0);
  const unit = modeKey === 'b2b' ? 500 : 100;
  deals.forEach((d) => { d.value = Math.max(unit, Math.round((d.value * P.pipeline) / raw / unit) * unit); });
  const diff = P.pipeline - deals.reduce((a, d) => a + d.value, 0);
  deals.sort((a, b) => b.value - a.value)[0].value += diff;
  // Fix days-in-stage averages to match the stage figures exactly.
  for (let c = 0; c < 5; c++) {
    const colDeals = deals.filter((d) => d.col === c);
    if (!colDeals.length) continue;
    const want = M.stageAvg[c] * colDeals.length;
    const have = colDeals.reduce((a, d) => a + d.daysInStage, 0);
    colDeals[0].daysInStage = Math.max(1, colDeals[0].daysInStage + want - have);
  }
  leads.filter((l) => l.stage === 6).forEach((l, k) => {
    deals.push({ ...l, col: 5, daysInStage: 0, value: P.wonVals[k], cycleDays: P.wonDays[k] });
  });
  deals.forEach((d) => {
    const t = M.stageTargets[d.col];
    d.status = d.col === 5 ? 'won' : d.daysInStage <= t ? 'on-track' : d.daysInStage <= t * 1.5 ? 'slowing' : 'at-risk';
  });
  deals.sort((a, b) => a.col - b.col || b.daysInStage - a.daysInStage);

  const labels = monthLabels();
  const h = M.history;
  const win = (arr) => (isLast ? arr.slice(0, 6) : arr.slice(1));
  const trendLabels = win(labels);

  return { M, P, leads, deals, labels: trendLabels, currentLabel: trendLabels[5],
           history: { leads: win(h.leads), won: win(h.won), wonValue: win(h.wonValue), pipeline: win(h.pipeline), days: win(h.days) },
           wonValue: P.wonVals.reduce((a, b) => a + b, 0), nWon };
}

// Derived metrics from the (possibly user-edited) deal list.
export function metrics(ssot, deals) {
  const { M, P } = ssot;
  const open = deals.filter((d) => d.col < 5);
  const won = deals.filter((d) => d.col === 5);
  const cols = M.boardStages.map((name, c) => {
    const ds = deals.filter((d) => d.col === c);
    const avg = ds.length ? Math.round(ds.reduce((a, d) => a + d.daysInStage, 0) / ds.length) : 0;
    return { name, deals: ds, count: ds.length, value: ds.reduce((a, d) => a + d.value, 0), avgDays: avg, target: M.stageTargets[c] };
  });
  const bottleneck = cols.slice(0, 5).reduce((b, c) => (c.avgDays / c.target > b.avgDays / b.target ? c : b), cols[0]);
  // Funnel reflects board edits: added deals enter at New/Good fit, wins come from the board.
  const added = deals.filter((d) => String(d.id).startsWith('N')).length;
  const funnel = P.funnel.map((v, i) => (i === 6 ? won.length : i <= 1 ? v + added : v));
  const conv = funnel.slice(1).map((v, i) => Math.round((v / funnel[i]) * 100));
  const wonBySource = M.sources.map((_, i) => won.filter((d) => d.sourceIdx === i));
  const worstIdx = conv.indexOf(Math.min(...conv));
  return {
    open, won, cols, bottleneck, conv, worstIdx, funnel, wonBySource, added,
    pipeline: open.reduce((a, d) => a + d.value, 0),
    wonValue: won.reduce((a, d) => a + d.value, 0),
    days: won.length ? Math.round(won.reduce((a, d) => a + (d.cycleDays || P.days), 0) / won.length) : P.days,
  };
}
