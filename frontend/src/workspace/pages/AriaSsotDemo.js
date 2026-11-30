import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Sparkles, Download, CalendarClock, ChevronDown } from 'lucide-react';
import html2canvas from 'html2canvas';
import jsPDF from 'jspdf';
import { buildSsot, metrics, CURRENCIES, OWNERS, fmtMoney } from '../demoData/ssotData';
import { T, Ctx, Card, Sheet, RecordsTable, Num } from './ssot/ui';
import { TodaySummary, NumberCards, LeadFunnel, LeadSources, MonthlyTrend } from './ssot/OverviewTop';
import { PipelineBoard, DealDrawer } from './ssot/PipelineBoard';
import { IdealCustomers, AriaActions, ProcessMap } from './ssot/OverviewBottom';
import { SourceTable, RevenueTab, DataHealthTab } from './ssot/OtherTabs';
import { openCalendlyPopup } from '../../lib/calendlyPopup';
import { getOrCreateSessionId, postAnalytics } from '../../lib/demoSession';

const TABS = [['overview', 'Overview'], ['crm', 'CRM pipeline'], ['icp', 'Ideal customers'], ['process', 'Sales process'],
  ['marketing', 'Marketing'], ['revenue', 'Revenue'], ['health', 'Data health']];
const PERIODS = [['this', 'This month'], ['last', 'Last month']];

const STYLE = `@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600&display=swap');
@keyframes ssotGrow { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@keyframes ssotRise { from { transform: scaleY(0); } to { transform: scaleY(1); } }
@keyframes ssotSlide { from { transform: translateX(24px); opacity: 0; } to { transform: none; opacity: 1; } }
.ssot-grow { transform-origin: left; animation: ssotGrow 700ms cubic-bezier(.2,.7,.2,1) both; }
.ssot-rise { transform-origin: bottom; animation: ssotRise 700ms cubic-bezier(.2,.7,.2,1) both; }
.ssot-slide { animation: ssotSlide 220ms ease-out both; }`;

function buildActions(ssot) {
  const { deals, M } = ssot;
  const quiet = deals.filter((d) => d.col === 3).sort((a, b) => b.daysInStage - a.daysInStage)[0];
  const rank = { 'on-track': 0, slowing: 1, 'at-risk': 2 };
  const close = deals.filter((d) => d.col === 4).sort((a, b) => rank[a.status] - rank[b.status] || b.value - a.value)[0];
  const hotScore = (d) => (d.sourceIdx === 3 ? 2 : 0) + (d.segIdx === 0 ? 1 : 0);
  const hot = deals.filter((d) => d.col === 0).sort((a, b) => hotScore(b) - hotScore(a) || b.value - a.value)[0];
  const L = M.L;
  return [
    { id: 'a1', kind: 'quiet', dealId: quiet.id, value: quiet.value, to: `Main contact · ${quiet.name}`,
      title: `${quiet.name} is going quiet — drafted a check-in`, reason: `${M.key === 'b2b' ? 'Proposal' : 'Quote'} sent ${quiet.daysInStage} days ago, no reply since.`,
      subject: 'Anything I can unblock?',
      body: `Hi — I know things get busy. Is there anything on the ${L.proposal.toLowerCase()} I can clarify or adjust so you can decide this week?\n\nIf timing has changed, just tell me and I'll pause.\n\n— ${quiet.owner.name}, Your Company` },
    { id: 'a2', kind: 'close', dealId: close.id, value: close.value, to: `Decision maker · ${close.name}`,
      title: `${close.name} is ready to close — drafted the agreement email`, reason: `Said yes on the last call; ${close.daysInStage} days in ${M.boardStages[4]}.`,
      subject: 'Next steps and agreement',
      body: `Thanks for the great call. As agreed, I've attached the agreement with the terms we discussed. If you sign by Friday we can start onboarding next week.\n\n— ${close.owner.name}, Your Company` },
    { id: 'a3', kind: 'hot', dealId: hot.id, value: hot.value, to: `New ${L.lead} · ${hot.name}`,
      title: `${hot.name} is a hot ${L.lead} — drafted a fast reply`, reason: `From ${hot.source}; viewed pricing 3 times today and fits ${hot.segment}.`,
      subject: 'Quick question about your plans',
      body: `Hi — thanks for reaching out. Based on what you shared, ${M.key === 'b2b' ? 'teams like yours' : 'people in your situation'} usually start with a 20-minute call. Does tomorrow at 11 or 3 work?\n\n— ${hot.owner.name}, Your Company` },
  ];
}

export default function AriaSsotDemo() {
  const [params, setParams] = useSearchParams();
  const [mode, setMode] = useState(params.get('mode') === 'b2c' ? 'b2c' : 'b2b');
  const [period, setPeriod] = useState('this');
  const [currency, setCurrency] = useState(() => { try { return localStorage.getItem('aria-ssot-currency') || 'USD'; } catch (_) { return 'USD'; } });
  const [tab, setTab] = useState(TABS.some(([k]) => k === params.get('tab')) ? params.get('tab') : 'overview');
  const ssot = useMemo(() => {
    const d = buildSsot(mode, period);
    if (period === 'last') {
      const stages = [...d.M.boardStages];
      stages[5] = stages[5].replace('this month', 'last month');
      d.M = { ...d.M, boardStages: stages };
    }
    return d;
  }, [mode, period]);
  const [deals, setDeals] = useState(ssot.deals);
  const [segments, setSegments] = useState(ssot.M.segments);
  const [approved, setApproved] = useState({});
  const [records, setRecords] = useState(null);
  const [dealId, setDealId] = useState(null);
  const [askOpen, setAskOpen] = useState(false);
  const [highlight, setHighlight] = useState(false);
  const [exporting, setExporting] = useState(false);
  const boardRef = useRef(null);
  const actionsRef = useRef(null);
  const captureRef = useRef(null);

  useEffect(() => { setDeals(ssot.deals); setSegments(ssot.M.segments); setApproved({}); }, [ssot]);
  useEffect(() => { try { localStorage.setItem('aria-ssot-currency', currency); } catch (_) {} }, [currency]);
  useEffect(() => {
    setParams((prev) => {
      const n = new URLSearchParams(prev);
      if (mode === 'b2c') n.set('mode', 'b2c'); else n.delete('mode');
      if (tab !== 'overview') n.set('tab', tab); else n.delete('tab');
      return n;
    }, { replace: true });
  }, [mode, tab, setParams]);

  const apiUrl = process.env.REACT_APP_BACKEND_URL;
  const sessionId = useMemo(() => getOrCreateSessionId(), []);
  useEffect(() => {
    postAnalytics(apiUrl, 'view', { session_id: sessionId, company: null, mode, scenario: 'default',
      source: params.get('source') || 'direct', path: '/aria-demo', referrer: document.referrer || null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);
  useEffect(() => {
    const beat = () => { if (!document.hidden) postAnalytics(apiUrl, 'heartbeat', { session_id: sessionId, company: null, mode, scenario: 'default', tab }); };
    beat();
    const id = setInterval(beat, 30000);
    return () => clearInterval(id);
  }, [apiUrl, sessionId, mode, tab]);

  const k = useMemo(() => metrics(ssot, deals), [ssot, deals]);
  const baseActions = useMemo(() => buildActions(ssot), [ssot]);
  // An action disappears once its deal has been moved on the board.
  const actions = useMemo(() => baseActions.filter((a) => {
    const orig = ssot.deals.find((d) => d.id === a.dealId);
    const now = deals.find((d) => d.id === a.dealId);
    return now && orig && now.col === orig.col;
  }), [baseActions, ssot, deals]);
  const sym = CURRENCIES.find(([c]) => c === currency)[1];

  const moveDeal = useCallback((id, col) => {
    setDeals((prev) => prev.map((d) => {
      if (d.id !== id || d.col === col) return d;
      const won = col === 5;
      return { ...d, col, daysInStage: 0, status: won ? 'won' : 'on-track', cycleDays: won ? Math.max(1, d.createdAgo) : d.cycleDays };
    }));
  }, []);
  const addDeal = useCallback(({ name, segIdx, value }) => {
    setDeals((prev) => [{ id: `N${Date.now()}`, name, segIdx, segment: ssot.M.segments[segIdx].name, source: 'Added manually', sourceIdx: -1,
      stage: 1, stageName: ssot.M.funnelStages[1], owner: OWNERS[0], created: 'Today', createdAgo: 0, col: 0, daysInStage: 0, value, status: 'on-track' }, ...prev]);
  }, [ssot]);
  const openRecords = useCallback((title, kind, rows) => setRecords({ title, kind, rows }), []);
  const openDeal = useCallback((d) => { setRecords(null); setDealId(d.id); }, []);

  const showStuck = () => {
    setTab('overview');
    setHighlight(true);
    setTimeout(() => boardRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
    setTimeout(() => setHighlight(false), 4000);
  };
  const review = () => { setTab('overview'); setTimeout(() => actionsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50); };

  const exportPdf = async () => {
    if (!captureRef.current) return;
    setExporting(true);
    try {
      const canvas = await html2canvas(captureRef.current, { scale: 1.5, backgroundColor: T.canvas, useCORS: true });
      const pdf = new jsPDF({ orientation: 'portrait', unit: 'pt', format: 'a4' });
      const w = pdf.internal.pageSize.getWidth(), ph = pdf.internal.pageSize.getHeight();
      const h = (canvas.height * w) / canvas.width;
      const img = canvas.toDataURL('image/jpeg', 0.85);
      for (let y = 0; y < h; y += ph) { if (y > 0) pdf.addPage(); pdf.addImage(img, 'JPEG', 0, -y, w, h); }
      pdf.save(`aria-${tab}-sample.pdf`);
    } finally { setExporting(false); }
  };

  const book = () => {
    const base = process.env.REACT_APP_CALENDLY_URL;
    if (!base) return;
    postAnalytics(apiUrl, 'event', { session_id: sessionId, kind: 'book_clicked', data: { from: 'ssot-demo' } });
    openCalendlyPopup(base, { source: 'aria-demo', demoUrl: window.location.href, mode });
  };

  const periodWord = period === 'this' ? 'this month' : 'last month';
  const ctx = { periodWord, M: ssot.M, P: ssot.P, leads: ssot.leads, history: ssot.history, labels: ssot.labels, period, deals, k, sym,
    openRecords, openDeal, moveDeal, addDeal, actions };
  const deal = deals.find((d) => d.id === dealId);
  const pending = actions.filter((a) => !approved[a.id]);
  const actionsValue = pending.reduce((a, x) => a + x.value, 0);

  return (
    <Ctx.Provider value={ctx}>
      <style>{STYLE}</style>
      <div className="min-h-screen" style={{ background: T.canvas, color: T.ink, fontFamily: T.sans }} data-testid="ssot-demo">
        <Header mode={mode} setMode={setMode} period={period} setPeriod={setPeriod} currency={currency} setCurrency={setCurrency}
          onExport={exportPdf} exporting={exporting} onAsk={() => setAskOpen(true)} onBook={book} />
        <nav className="border-b" style={{ borderColor: T.line }}>
          <div className="max-w-[1400px] mx-auto px-4 md:px-6 flex gap-1 overflow-x-auto">
            {TABS.map(([key, label]) => (
              <button key={key} onClick={() => setTab(key)} data-testid={`tab-${key}`}
                className="relative px-3 md:px-4 py-3 text-sm whitespace-nowrap"
                style={{ color: tab === key ? T.ink : T.muted, fontWeight: tab === key ? 600 : 500 }}>
                {label}
                {tab === key && <span className="absolute left-2 right-2 -bottom-px h-[2px] rounded-full" style={{ background: T.ink }} />}
              </button>
            ))}
          </div>
        </nav>
        <main ref={captureRef} className="max-w-[1400px] mx-auto px-4 md:px-6 py-6 space-y-8" data-testid={`screen-${tab}`}>
          {tab === 'overview' && (
            <>
              <TodaySummary actionsValue={actionsValue} actionsCount={pending.length} onReview={review} onStuck={showStuck} />
              <NumberCards />
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4" data-testid="three-charts">
                <LeadFunnel /><LeadSources /><MonthlyTrend />
              </div>
              <PipelineBoard highlight={highlight} boardRef={boardRef} />
              <IdealCustomers segments={segments} setSegments={setSegments} />
              <AriaActions actions={actions} approved={approved} onApprove={(id) => setApproved((a) => ({ ...a, [id]: true }))} actionsRef={actionsRef} />
              <ProcessMap />
            </>
          )}
          {tab === 'crm' && (
            <>
              <PipelineBoard highlight={highlight} boardRef={boardRef} />
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <LeadFunnel />
                <Card className="lg:col-span-2">
                  <div className="text-sm mb-3" style={{ color: T.ink, fontWeight: 600 }}>All open {ssot.M.L.deals}</div>
                  <RecordsTable rows={k.open} kind="deals" onRowClick={openDeal} />
                </Card>
              </div>
            </>
          )}
          {tab === 'icp' && (<><IdealCustomers segments={segments} setSegments={setSegments} /><LeadSources /></>)}
          {tab === 'process' && (<><ProcessMap /><div className="grid grid-cols-1 lg:grid-cols-2 gap-4"><LeadFunnel /><AriaActions actions={actions} approved={approved} onApprove={(id) => setApproved((a) => ({ ...a, [id]: true }))} actionsRef={actionsRef} /></div></>)}
          {tab === 'marketing' && (<><div className="grid grid-cols-1 lg:grid-cols-2 gap-4"><LeadSources /><MonthlyTrend /></div><SourceTable /></>)}
          {tab === 'revenue' && <RevenueTab segments={segments} />}
          {tab === 'health' && <DataHealthTab />}
          <div className="text-[11px] text-center pt-4" style={{ color: T.muted }}>All figures are generic sample data · Powered by ARIA</div>
        </main>
        {records && (
          <Sheet title={records.title} sub="The records behind this number" onClose={() => setRecords(null)} wide>
            <RecordsTable rows={records.rows} kind={records.kind} onRowClick={records.kind === 'deals' ? openDeal : undefined} />
          </Sheet>
        )}
        {deal && <DealDrawer deal={deal} onClose={() => setDealId(null)} />}
        {askOpen && <AskAria onClose={() => setAskOpen(false)} onStuck={() => { setAskOpen(false); showStuck(); }} />}
      </div>
    </Ctx.Provider>
  );
}

function Pick({ value, options, onChange, testid, label }) {
  return (
    <label className="relative inline-flex items-center text-xs rounded-full pl-3 pr-7 py-1.5" style={{ background: T.card, border: `1px solid ${T.line}`, fontWeight: 600 }}>
      {label && <span className="mr-1" style={{ color: T.muted, fontWeight: 500 }}>{label}</span>}
      <select value={value} onChange={(e) => onChange(e.target.value)} data-testid={testid}
        className="appearance-none bg-transparent outline-none pr-1 cursor-pointer" style={{ color: T.ink }}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
      <ChevronDown size={12} className="absolute right-2.5 pointer-events-none" style={{ color: T.muted }} />
    </label>
  );
}

function Header({ mode, setMode, period, setPeriod, currency, setCurrency, onExport, exporting, onAsk, onBook }) {
  return (
    <header className="max-w-[1400px] mx-auto px-4 md:px-6 pt-6 pb-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4" data-testid="ssot-header">
      <div className="flex items-center gap-3">
        <div className="w-11 h-11 rounded-xl flex items-center justify-center text-[10px] shrink-0"
          style={{ border: `1.5px dashed ${T.line}`, color: T.muted, background: T.card }} data-testid="logo-placeholder">Logo</div>
        <div>
          <div className="text-2xl leading-tight" style={{ fontFamily: T.serif, fontWeight: 600 }} data-testid="company-name">Your Company</div>
          <div className="text-xs inline-flex items-center gap-1" style={{ color: T.muted }} data-testid="powered-by">
            <Sparkles size={11} style={{ color: T.aria }} /> Powered by ARIA · sample data
          </div>
        </div>
      </div>
      <div className="flex items-center gap-2 flex-wrap">
        <div className="inline-flex rounded-full p-0.5" style={{ background: T.card, border: `1px solid ${T.line}` }} data-testid="mode-switch">
          {[['b2b', 'B2B'], ['b2c', 'B2C']].map(([k, l]) => (
            <button key={k} onClick={() => setMode(k)} data-testid={`mode-${k}`} data-active={mode === k ? 'true' : 'false'}
              className="px-3.5 py-1 rounded-full text-xs" style={{ background: mode === k ? T.ink : 'transparent', color: mode === k ? '#fff' : T.muted, fontWeight: 600 }}>
              {l}
            </button>
          ))}
        </div>
        <Pick value={period} options={PERIODS} onChange={setPeriod} testid="period-filter" />
        <Pick value={currency} options={CURRENCIES.map(([c, s]) => [c, `${s} ${c}`])} onChange={setCurrency} testid="currency-select" label="Currency" />
        <button onClick={onExport} disabled={exporting} data-testid="export-pdf-btn" className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full disabled:opacity-60"
          style={{ background: T.card, border: `1px solid ${T.line}`, fontWeight: 600 }}>
          <Download size={12} /> {exporting ? 'Exporting…' : 'Export PDF'}
        </button>
        <button onClick={onBook} data-testid="book-walkthrough-btn" className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full"
          style={{ background: T.ink, color: '#fff', fontWeight: 600 }}>
          <CalendarClock size={12} /> Book a walkthrough
        </button>
        <button onClick={onAsk} data-testid="ask-aria-btn" className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full"
          style={{ background: T.aria, color: '#fff', fontWeight: 600 }}>
          <Sparkles size={12} /> Ask ARIA
        </button>
      </div>
    </header>
  );
}

function AskAria({ onClose, onStuck }) {
  const { M, P, k, leads, sym, openRecords } = useSsotCtx();
  const srcRows = M.sources.map((s, i) => ({ s, n: P.sources[i], won: k.wonBySource[i] }));
  const best = [...srcRows].sort((a, b) => b.won.length / b.n - a.won.length / a.n)[0];
  const atRisk = k.open.filter((d) => d.status === 'at-risk');
  const qa = [
    { q: `Where am I losing ${M.L.deals}?`, a: `Between ${M.funnelStages[k.worstIdx]} and ${M.funnelStages[k.worstIdx + 1]}: only ${k.conv[k.worstIdx]}% move on, and ${k.bottleneck.count} ${M.L.deals} wait ${k.bottleneck.avgDays} days in ${k.bottleneck.name} (target ${k.bottleneck.target}).`,
      cta: ['Show where it\'s stuck', onStuck] },
    { q: 'Which source should I double down on?', a: `${best.s}: ${best.won.length} ${M.L.won} from ${best.n} ${M.L.leads} — the best rate of any source.`,
      cta: [`See ${best.s} ${M.L.leads}`, () => openRecords(`${M.L.Leads} from ${best.s}`, 'leads', leads.filter((l) => l.source === best.s))] },
    { q: 'What should I do today?', a: `Call the ${atRisk.length} at-risk ${M.L.deals} (${fmtMoney(atRisk.reduce((a, d) => a + d.value, 0), sym)}) and approve the drafted ARIA actions.`,
      cta: [`See at-risk ${M.L.deals}`, () => openRecords(`At-risk ${M.L.deals}`, 'deals', atRisk)] },
  ];
  return (
    <Sheet title="Ask ARIA" sub="Answers come from the numbers on this page · sample data" onClose={onClose} testid="ask-aria-sheet">
      <div className="space-y-3">
        {qa.map((x, i) => (
          <Card key={x.q} testid={`ask-aria-q-${i}`}>
            <div className="text-sm" style={{ color: T.ink, fontWeight: 600 }}>{x.q}</div>
            <div className="text-sm mt-1.5" style={{ color: T.muted }}>{x.a}</div>
            <Num onClick={() => { onClose(); x.cta[1](); }} testid={`ask-aria-cta-${i}`} className="text-xs mt-3" style={{ color: T.aria, fontWeight: 600 }}>{x.cta[0]} →</Num>
          </Card>
        ))}
      </div>
    </Sheet>
  );
}

function useSsotCtx() { return React.useContext(Ctx); }
