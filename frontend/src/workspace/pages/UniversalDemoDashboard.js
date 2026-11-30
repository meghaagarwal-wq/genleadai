/**
 * ARIA Universal Demo Dashboard — iter173 (dark/violet)
 *
 * Public sales demo. Zero backend calls except optional /api/enrich.
 *
 * Iter173 upgrades:
 *   - Theme migrated to dark/violet to match marketing + real product.
 *   - Personalisation overlay: prospect pastes their domain → theatrical
 *     scan → dashboard rebuilds around their company.
 *   - Deep-link support: ?company=<domain>&mode=<b2c|b2b|hybrid>&scenario=
 *   - Command Center tab: hero saved-counter + Approvals queue.
 *   - Instinct Feed tab: live-streaming signal cards (every 15–25 s).
 *   - Approvals + streaming feed increment a live "ARIA saved you" tile.
 */
import React, { useEffect, useMemo, useRef, useState, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ResponsiveSankey } from '@nivo/sankey';
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
  LineChart, Line, Area, AreaChart, Legend,
} from 'recharts';
import {
  ArrowRight, TrendingUp, TrendingDown, CircleDot, Sparkles, Zap, Calendar,
  Database, Activity, Users, DollarSign, ChevronRight, Play, Pause,
  CheckCircle2, AlertTriangle, Clock, GitBranch, ArrowUpRight, Download,
  ChevronDown, Home, Edit2, Link2, CalendarClock, Sun, Moon, Check, Target, Building2, Layers,
} from 'lucide-react';
import html2canvas from 'html2canvas';
import jsPDF from 'jspdf';
import { PERSONAS, AUTOMATION_FLOWS } from '../demoData/mockPersonas';
import {
  APPROVALS, INSTINCT_TEMPLATES, inferICPFromKeywords,
} from '../demoData/liveContent';
import { buildStory, money, genericProfile } from '../demoData/storyBuilder';
import PersonalizationOverlay from './demo/PersonalizationOverlay';
import CommandCenterScreen  from './demo/CommandCenterScreen';
import InstinctFeedScreen   from './demo/InstinctFeedScreen';
import AskAriaBar           from './demo/AskAriaBar';
import RecordDemoButton     from './demo/RecordDemoButton';
import PrefillPrompt        from './demo/PrefillPrompt';
import ProfileEditor        from './demo/ProfileEditor';
import { openCalendlyPopup } from '../../lib/calendlyPopup';
import { getOrCreateSessionId, getIdentity, setIdentity, postAnalytics } from '../../lib/demoSession';

// ───── theme tokens — mutable so existing closures see the active theme ─────
const DARK_T = {
  canvas:     '#0B0A14',
  card:       '#16151F',
  cardElev:   '#1F1D2E',
  accent:     '#A46FE8',
  accentDeep: '#7C35DC',
  accentSoft: 'rgba(124,53,220,0.15)',
  ink:        '#EAE7F5',
  muted:      '#8B849E',
  line:       '#28243A',
  success:    '#4ADE80',
  warn:       '#FBBF24',
  danger:     '#F87171',
  chartPalette: ['#A46FE8', '#7BC58F', '#F2B84B', '#F87171', '#5FB1B8', '#E38FB0', '#EA9A54'],
  fontDisplay: '"Fraunces", "Plus Jakarta Sans", ui-serif, serif',
  fontUi:      '"Plus Jakarta Sans", "Inter", system-ui, sans-serif',
};
const LIGHT_T = {
  canvas:     '#F7F6F1',
  card:       '#FFFFFF',
  cardElev:   '#FDFBF5',
  accent:     '#7C35DC',
  accentDeep: '#6D28D9',
  accentSoft: 'rgba(124,53,220,0.10)',
  ink:        '#1C1917',
  muted:      '#78716C',
  line:       '#E7E5DE',
  success:    '#15803D',
  warn:       '#B45309',
  danger:     '#B91C1C',
  chartPalette: ['#7C35DC', '#15803D', '#D97706', '#B91C1C', '#0E7490', '#DB2777', '#C2410C'],
  fontDisplay: '"Fraunces", "Plus Jakarta Sans", ui-serif, serif',
  fontUi:      '"Plus Jakarta Sans", "Inter", system-ui, sans-serif',
};
// `T` is referenced throughout this module via closure; mutating its
// properties when the theme toggles means every component picks up the
// new tokens on its next render (which the state change below triggers).
const T = { ...DARK_T };
function applyThemeTokens(theme) {
  const src = theme === 'light' ? LIGHT_T : DARK_T;
  Object.keys(T).forEach((k) => { delete T[k]; });
  Object.assign(T, src);
}

const TABS = [
  { key: 'command',  label: 'Command Center', icon: Home },
  { key: 'icp',      label: 'ICP',            icon: Target,     b2bOnly: true },
  { key: 'accounts', label: 'Accounts',       icon: Building2,  b2bOnly: true },
  { key: 'pipeline', label: 'Pipeline',       icon: Layers,     b2bOnly: true },
  { key: 'gtm',      label: 'GTM Process',    icon: GitBranch },
  { key: 'channels', label: 'Channels',       icon: Activity },
  { key: 'team',     label: 'Team',           icon: Users,      b2bOnly: true },
  { key: 'revenue',  label: 'Revenue',        icon: DollarSign },
  { key: 'health',   label: 'Data Health',    icon: Database },
];
const tabsFor = (mode) => TABS.filter((t) => mode !== 'b2c' || !t.b2bOnly);

// ─── Scenario presets (revenue/orders multipliers per persona) ─────────
const SCENARIOS = {
  default:        { key: 'default',        label: 'Default',        blurb: 'Baseline numbers'         },
  'just-launched': { key: 'just-launched', label: 'Just launched',  blurb: 'Small volume · high delta' },
  scaling:        { key: 'scaling',        label: 'Scaling',        blurb: 'Growing · strong ROAS'     },
  plateaued:      { key: 'plateaued',      label: 'Plateaued',      blurb: 'Flat · needs unlock'       },
};

// Multipliers applied to numeric-looking KPI values by matching the leading
// unit ($, k, M, x, %, digits) and rescaling. Non-numeric strings pass through.
const SCENARIO_TRANSFORMS = {
  default:        { mul: 1.00, deltaMul: 1.00, tone: null },
  'just-launched': { mul: 0.18, deltaMul: 1.8, tone: 'up' },
  scaling:        { mul: 1.35, deltaMul: 1.4, tone: 'up' },
  plateaued:      { mul: 0.92, deltaMul: 0.2, tone: 'down' },
};

function rescaleNumericString(s, mul) {
  if (typeof s !== 'string') return s;
  const m = s.match(/^(-?)(\$)?([\d,.]+)\s*(K|M|k|m|x|%|pt)?(.*)$/);
  if (!m) return s;
  const [, sign, dollar, num, unit, rest] = m;
  const n = parseFloat(num.replace(/,/g, ''));
  if (!isFinite(n)) return s;
  const scaled = n * mul;
  const formatted = scaled >= 1000
    ? scaled.toLocaleString(undefined, { maximumFractionDigits: 0 })
    : scaled.toLocaleString(undefined, { maximumFractionDigits: scaled < 10 ? 1 : 0 });
  return `${sign || ''}${dollar || ''}${formatted}${unit || ''}${rest || ''}`;
}

function applyScenario(persona, scenarioKey) {
  const t = SCENARIO_TRANSFORMS[scenarioKey] || SCENARIO_TRANSFORMS.default;
  if (scenarioKey === 'default') return persona;
  return {
    ...persona,
    header: {
      ...persona.header,
      kpis: persona.header.kpis.map((k) => ({
        ...k,
        value: rescaleNumericString(k.value, t.mul),
        delta: t.tone === 'down' ? '−2%' : rescaleNumericString(k.delta, t.deltaMul),
        tone: t.tone || k.tone,
      })),
      revenueSpark: persona.header.revenueSpark.map((p) => ({
        ...p,
        value: Math.round(p.value * t.mul),
      })),
    },
  };
}

// "$12.4K pipeline" → 12400 (legacy sample cards carry only a label)
function parseMoney(s) {
  const m = String(s || '').match(/\$([\d.,]+)\s*([KM]?)/i);
  if (!m) return 0;
  const n = parseFloat(m[1].replace(/,/g, ''));
  return Math.round(n * ({ K: 1e3, M: 1e6 }[m[2].toUpperCase()] || 1));
}

// ─────────────────────────────────────────────────────────────────
// Root
// ─────────────────────────────────────────────────────────────────
export default function UniversalDemoDashboard() {
  const [params, setParams] = useSearchParams();
  // ── URL params: ?company=<domain>&brand=&tagline=&mode=&scenario= ──
  const companyParam    = params.get('company') || null;
  const profileEditParam = params.get('profile') || null;
  const brandOverride   = params.get('brand')   || null;
  const taglineOverride = params.get('tagline') || null;
  const initialMode     = ['b2c', 'b2b', 'hybrid'].includes(params.get('mode')) ? params.get('mode') : 'b2b';
  const initialScenario = Object.keys(SCENARIOS).includes(params.get('scenario')) ? params.get('scenario') : 'default';

  const [mode, setMode]         = useState(initialMode);
  const [scenario, setScenario] = useState(initialScenario);
  const [tab, setTab]           = useState(() => (tabsFor(initialMode).some((t) => t.key === params.get('tab')) ? params.get('tab') : 'command'));
  useEffect(() => {
    if (!tabsFor(mode).some((t) => t.key === tab)) setTab('command');
  }, [mode, tab]);
  const [exporting, setExporting] = useState(false);
  const [showOverlay, setShowOverlay] = useState(!companyParam && !brandOverride);
  // enrichment holds the prospect's { companyName, tagline, logoUrl, keywords }.
  const [enrichment, setEnrichment] = useState(null);
  // Theme — light or dark. Persisted in localStorage. Mutating module-level
  // T lets every closure in this file see the new tokens on the next render.
  const [theme, setTheme] = useState(() => {
    if (typeof window === 'undefined') return 'dark';
    const q = new URL(window.location.href).searchParams.get('theme');
    if (q === 'light' || q === 'dark') return q;
    return window.localStorage.getItem('aria-demo-theme') || 'light';
  });
  // Apply synchronously BEFORE first render so initial paint matches.
  applyThemeTokens(theme);
  useEffect(() => {
    applyThemeTokens(theme);
    try { window.localStorage.setItem('aria-demo-theme', theme); } catch (_) {}
  }, [theme]);
  const captureRef = useRef(null);
  const apiUrl = process.env.REACT_APP_BACKEND_URL || '';

  // iter177 — Stable per-browser session id + identity (prefilled Calendly later)
  const sessionIdRef = useRef(null);
  if (sessionIdRef.current === null) sessionIdRef.current = getOrCreateSessionId();
  const sessionId = sessionIdRef.current;
  const [identity, setIdentityState] = useState(() => getIdentity());

  // Deep-link: if ?company=<domain> is present, hit /api/enrich silently.
  // Skip if enrichment already came from a sample click (source==='sample'),
  // so we don't clobber preset data with lower-quality scraped data.
  useEffect(() => {
    if (!companyParam) return;
    if (enrichment?.source === 'sample' && enrichment?.domain === companyParam) return;
    let cancelled = false;
    const ctrl = new AbortController();
    const timeout = setTimeout(() => ctrl.abort(), 25000);
    const edited = profileEditParam
      ? fetch(`${apiUrl}/api/enrich/profile/${encodeURIComponent(profileEditParam)}`, { signal: ctrl.signal })
          .then((r) => (r.ok ? r.json() : null)).catch(() => null)
      : Promise.resolve(null);
    fetch(`${apiUrl}/api/enrich?domain=${encodeURIComponent(companyParam)}`, { signal: ctrl.signal })
      .then((r) => r.json())
      .then(async (data) => {
        const e = await edited;
        if (!cancelled) setEnrichment(e?.profile ? { ...data, profile: e.profile } : data);
      })
      .catch(() => {
        if (cancelled) return;
        const clean = companyParam.replace(/^https?:\/\//, '').replace(/^www\./, '').split('/')[0].toLowerCase();
        const root = clean.split('.')[0].replace(/-/g, ' ');
        const name = root.replace(/\b\w/g, (c) => c.toUpperCase()) || 'Your Company';
        setEnrichment({
          domain: clean,
          companyName: name,
          tagline: null,
          logoUrl: null,
          keywords: [],
          source: 'fallback',
          profile: genericProfile(clean, name),
        });
      })
      .finally(() => clearTimeout(timeout));
    return () => { cancelled = true; ctrl.abort(); clearTimeout(timeout); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyParam, apiUrl]);

  const profile = enrichment?.profile || null;
  const profileLoading = !!companyParam && !enrichment;
  const [showEditor, setShowEditor] = useState(false);
  const handleProfileSaved = useCallback((id, edited) => {
    setEnrichment((prev) => ({ ...(prev || {}), domain: edited.domain, profile: edited }));
    setParams((prev) => {
      const n = new URLSearchParams(prev);
      n.set('profile', id);
      n.set('company', edited.domain);
      return n;
    }, { replace: true });
    setShowEditor(false);
  }, [setParams]);

  const brand = useMemo(() => {
    const p = PERSONAS[mode].brand;
    return {
      companyName: profile?.name || enrichment?.companyName || brandOverride   || p.name,
      tagline:     profile?.summary || enrichment?.tagline || taglineOverride || p.tagline,
      logoUrl:     enrichment?.logoUrl     || null,
      inferredICP: enrichment ? inferICPFromKeywords(enrichment.keywords, mode) : null,
    };
  }, [enrichment, profile, brandOverride, taglineOverride, mode]);

  // Everything company-specific is generated from the profile in one place.
  const story = useMemo(
    () => (profile ? buildStory(profile, mode, scenario) : null),
    [profile, mode, scenario]
  );

  const persona = useMemo(() => {
    if (story) return story.persona;
    const scen = applyScenario(PERSONAS[mode], scenario);
    return { ...scen, brand: { ...scen.brand, name: brand.companyName, tagline: brand.tagline } };
  }, [story, mode, scenario, brand]);

  const [approvals, setApprovals] = useState(() => APPROVALS[initialMode] || []);
  const impactBase = story?.impactBase || { money: 4200, hours: 6.5, approved: 7, drafts: 19 };
  const ZERO_GAIN = { money: 0, hours: 0, approved: 0, sent: 0 };
  const [gain, setGain] = useState(ZERO_GAIN);
  useEffect(() => {
    setApprovals(story ? story.approvals : (APPROVALS[mode] || []));
    setGain(ZERO_GAIN);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, story]);
  const impact = {
    money: impactBase.money + gain.money, hours: impactBase.hours + gain.hours,
    approved: impactBase.approved + gain.approved, sent: gain.sent,
  };
  const savedMoney = impact.money;
  const savedHours = impact.hours;

  // Impact only moves when the user approves an action.
  const approvedDeals = useRef(new Set());
  useEffect(() => { approvedDeals.current = new Set(); }, [story]);
  const approvalsRef = useRef(approvals);
  approvalsRef.current = approvals;
  const handleApprove = useCallback((id) => {
    const a = approvalsRef.current.find((x) => x.id === id);
    if (!a) return;
    approvalsRef.current = approvalsRef.current.filter((x) => x.id !== id);
    if (a.dealId) approvedDeals.current.add(a.dealId);
    const amt = a.amount ?? parseMoney(a.value);
    setGain((v) => ({ money: v.money + amt, hours: v.hours + (a.hours ?? 0.5), approved: v.approved + 1, sent: v.sent + (a.drafts?.length || 0) }));
    setApprovals((prev) => prev.filter((x) => x.id !== id));
  }, []);

  // Ask ARIA injects a drafted-action card at the top of Approvals.
  const handleAddAction = useCallback((card) => {
    setTab('command');
    if (card.dealId && (approvedDeals.current.has(card.dealId)
        || approvalsRef.current.some((a) => a.dealId === card.dealId))) return false;
    setApprovals((prev) => [{ ...card, id: card.id || `ask-${Date.now()}`, _new: true }, ...prev]);
    return true;
  }, []);

  // iter174 — Copy shareable demo link with current mode/scenario/company.
  const [linkCopied, setLinkCopied] = useState(false);
  const handleCopyLink = useCallback(() => {
    const u = new URL(window.location.href);
    // Ensure current state is captured even if the URL is stale
    if (mode === 'b2b') u.searchParams.delete('mode');
    else u.searchParams.set('mode', mode);
    if (tab !== 'command') u.searchParams.set('tab', tab);
    else u.searchParams.delete('tab');
    if (scenario && scenario !== 'default') u.searchParams.set('scenario', scenario);
    else u.searchParams.delete('scenario');
    if (enrichment?.domain) u.searchParams.set('company', enrichment.domain);
    else if (companyParam) u.searchParams.set('company', companyParam);
    navigator.clipboard.writeText(u.toString());
    setLinkCopied(true);
    setTimeout(() => setLinkCopied(false), 1600);
  }, [mode, scenario, enrichment, companyParam, tab]);

  // iter176 — Book a walkthrough, passing the current demo URL + prospect
  // identity to Calendly so the booking form is prefilled.
  const calendlyBase = process.env.REACT_APP_CALENDLY_URL;
  const handleBookWalkthrough = useCallback(() => {
    if (!calendlyBase) return;
    const u = new URL(window.location.href);
    u.searchParams.set('mode', mode);
    if (scenario && scenario !== 'default') u.searchParams.set('scenario', scenario);
    if (enrichment?.domain) u.searchParams.set('company', enrichment.domain);
    postAnalytics(apiUrl, 'event', { session_id: sessionId, kind: 'book_clicked', data: { from: 'demo' } });
    openCalendlyPopup(calendlyBase, {
      source:   'aria-demo',
      demoUrl:  u.toString(),
      company:  enrichment?.domain || brand?.companyName,
      mode,
      scenario,
      name:     identity?.name  || '',
      email:    identity?.email || '',
    });
  }, [calendlyBase, mode, scenario, enrichment, brand, identity, apiUrl, sessionId]);

  // iter176/177 — Log a demo view (now session-aware) on mount + on
  // mode/scenario/company change. Fire-and-forget.
  const lastLoggedRef = useRef('');
  useEffect(() => {
    const source = params.get('source') || 'direct';
    const sig = `${enrichment?.domain || companyParam || ''}|${mode}|${scenario}|${source}`;
    if (sig === lastLoggedRef.current) return;
    lastLoggedRef.current = sig;
    postAnalytics(apiUrl, 'view', {
      session_id: sessionId,
      company:    enrichment?.domain || companyParam || null,
      mode, scenario, source,
      path:       '/aria-demo',
      referrer:   (typeof document !== 'undefined' ? document.referrer : '') || null,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, scenario, enrichment, companyParam]);

  // iter177 — Heartbeat every 30s so we can compute real dwell time. We
  // skip beats while the tab is hidden so idle open tabs don't inflate dwell.
  useEffect(() => {
    const beat = () => {
      if (typeof document !== 'undefined' && document.hidden) return;
      postAnalytics(apiUrl, 'heartbeat', {
        session_id: sessionId,
        company:    enrichment?.domain || companyParam || null,
        mode, scenario, tab,
      });
    };
    beat(); // one immediate beat so the server knows we're here
    const id = setInterval(beat, 30_000);
    return () => clearInterval(id);
  }, [apiUrl, sessionId, enrichment, companyParam, mode, scenario, tab]);

  // iter177 — Prefill prompt: open once after 120s if we don't have identity
  // and the prospect hasn't dismissed in the last 7 days.
  const [showPrefill, setShowPrefill] = useState(false);
  useEffect(() => {
    if (identity) return;
    const dismissedAt = (() => {
      try { return parseInt(window.localStorage.getItem('aria-demo-prefill-dismissed') || '0', 10); }
      catch (_) { return 0; }
    })();
    if (dismissedAt && Date.now() - dismissedAt < 7 * 24 * 60 * 60 * 1000) return;
    const id = setTimeout(() => setShowPrefill(true), 120_000);
    return () => clearTimeout(id);
  }, [identity]);

  const onPrefillSubmit = useCallback((ident) => {
    setIdentity(ident);
    setIdentityState(ident);
    postAnalytics(apiUrl, 'identify', { session_id: sessionId, ...ident });
  }, [apiUrl, sessionId]);
  const onPrefillClose = useCallback((submitted) => {
    setShowPrefill(false);
    if (!submitted) {
      try { window.localStorage.setItem('aria-demo-prefill-dismissed', String(Date.now())); } catch (_) {}
    }
  }, []);

  const handleNewSignal = useCallback(() => {}, []);

  const handleExportPDF = async () => {
    if (!captureRef.current || exporting) return;
    setExporting(true);
    try {
      const node = captureRef.current;
      const canvas = await html2canvas(node, {
        backgroundColor: T.canvas,
        scale: 2,
        useCORS: true,
        logging: false,
        windowWidth: node.scrollWidth,
        windowHeight: node.scrollHeight,
      });
      const imgData = canvas.toDataURL('image/jpeg', 0.92);
      const pdf = new jsPDF({ orientation: 'landscape', unit: 'pt', format: 'a4' });
      const pageW = pdf.internal.pageSize.getWidth();
      const pageH = pdf.internal.pageSize.getHeight();
      const imgW = pageW - 40;
      const imgH = (canvas.height * imgW) / canvas.width;
      if (imgH <= pageH - 40) {
        pdf.addImage(imgData, 'JPEG', 20, 20, imgW, imgH);
      } else {
        let sy = 0;
        const pxPerPage = ((pageH - 40) * canvas.width) / imgW;
        while (sy < canvas.height) {
          const sliceH = Math.min(pxPerPage, canvas.height - sy);
          const slice = document.createElement('canvas');
          slice.width = canvas.width;
          slice.height = sliceH;
          slice.getContext('2d').drawImage(canvas, 0, sy, canvas.width, sliceH, 0, 0, canvas.width, sliceH);
          pdf.addImage(slice.toDataURL('image/jpeg', 0.92), 'JPEG', 20, 20, imgW, (sliceH * imgW) / canvas.width);
          sy += sliceH;
          if (sy < canvas.height) pdf.addPage();
        }
      }
      const safe = (persona.brand.name || 'aria-demo').replace(/[^a-z0-9]+/gi, '-').toLowerCase();
      pdf.save(`${safe}-demo-${new Date().toISOString().slice(0, 10)}.pdf`);
    } finally {
      setExporting(false);
    }
  };

  const handleOverlayComplete = (payload) => {
    setEnrichment(payload);
    // If overlay ships a mode (e.g. from a sample click), honour it.
    if (payload?.mode && ['b2c', 'b2b', 'hybrid'].includes(payload.mode)) {
      setMode(payload.mode);
    }
    setShowOverlay(false);
    // Reflect the choice in the URL so the demo is now a shareable deep-link.
    if (payload?.domain) {
      const next = new URLSearchParams(params);
      next.set('company', payload.domain);
      if (payload.mode) next.set('mode', payload.mode);
      setParams(next, { replace: true });
    }
  };

  return (
    <div
      className="min-h-screen"
      style={{ background: T.canvas, color: T.ink, fontFamily: T.fontUi }}
      data-testid="universal-demo-dashboard"
    >
      <PersonalizationOverlay
        open={showOverlay}
        onCancel={() => setShowOverlay(false)}
        onComplete={handleOverlayComplete}
        apiUrl={apiUrl}
        T={T}
      />
      <PrefillPrompt
        open={showPrefill}
        onClose={onPrefillClose}
        onSubmit={onPrefillSubmit}
        brand={brand}
        T={T}
      />

      <TopBar
        mode={mode} setMode={setMode}
        scenario={scenario} setScenario={setScenario}
        brand={brand}
        onExport={handleExportPDF}
        exporting={exporting}
        onPersonalise={() => setShowOverlay(true)}
        onCopyLink={handleCopyLink}
        linkCopied={linkCopied}
        onBook={calendlyBase ? handleBookWalkthrough : null}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
        apiUrl={apiUrl}
        profile={profile}
        loading={profileLoading}
        onEditProfile={() => setShowEditor(true)}
      />
      {showEditor && profile && (
        <ProfileEditor profile={profile} apiUrl={apiUrl} onSaved={handleProfileSaved} onClose={() => setShowEditor(false)} T={T} />
      )}
      <TabBar tab={tab} setTab={setTab} mode={mode} />
      {profileLoading ? (
        <PersonalisingState domain={companyParam} />
      ) : (
      <main ref={captureRef} className="max-w-[1400px] mx-auto px-6 pb-16">
        {tab === 'command' && (
          <div className="pt-6 grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_380px] gap-6" data-testid="screen-command-center-layout">
            <div className="min-w-0">
              <AskAriaBar mode={mode} onAddAction={handleAddAction} T={T} overrideQA={story?.askAria} />
              <CommandCenterScreen
                persona={persona}
                approvals={approvals}
                brand={brand}
                savedMoney={savedMoney}
                savedHours={savedHours}
                approvedCount={impact.approved}
                draftsWritten={impactBase.drafts + impact.sent + approvals.reduce((s, a) => s + (a.drafts?.length || 0), 0)}
                onApprove={handleApprove}
                T={T}
              />
            </div>
            <aside className="min-w-0">
              <InstinctFeedScreen
                compact
                templates={story?.instinct || INSTINCT_TEMPLATES[mode] || INSTINCT_TEMPLATES.b2c}
                brand={brand}
                mode={mode}
                onNewCard={handleNewSignal}
                T={T}
              />
            </aside>
          </div>
        )}
        {tab === 'icp'      && <UpcomingScreen title="Who we sell to" step={2} items={['ICP segment cards with buying committee, pains, triggers and fit score', 'Win rate × deal size bubble chart', 'Industry × company-size win heatmap', 'Persona coverage and ICP drift', 'Edit ICP panel that re-scores every account']} />}
        {tab === 'accounts' && <UpcomingScreen title="Which companies matter" step={3} items={['Tier 1 / 2 / 3 pyramid', 'Account cards with fit, intent and next best action', 'Fit vs intent matrix', 'Account drawer with buying-committee map and engagement timeline']} />}
        {tab === 'pipeline' && <OverviewScreen persona={persona} />}
        {tab === 'gtm'      && <GtmScreen persona={persona} mode={mode} />}
        {tab === 'channels' && <ChannelsScreen persona={persona} />}
        {tab === 'team'     && <UpcomingScreen title="Team" step={7} items={['Rep cards with quota attainment', 'Capacity vs pipeline needed', 'Activity heatmap', "ARIA's contribution per rep"]} />}
        {tab === 'revenue'  && <RevenueScreen persona={persona} />}
        {tab === 'health'   && <HealthScreen persona={persona} />}
      </main>
      )}
    </div>
  );
}

function PersonalisingState({ domain }) {
  return (
    <div className="max-w-[1400px] mx-auto px-6 py-24 flex flex-col items-center text-center" data-testid="personalising-state">
      <div className="w-10 h-10 rounded-full border-2 animate-spin mb-5"
        style={{ borderColor: T.line, borderTopColor: T.accent }} />
      <div className="text-lg font-semibold" style={{ fontFamily: T.fontDisplay, color: T.ink }}>
        Building ARIA around {domain}
      </div>
      <div className="text-sm mt-2" style={{ color: T.muted }}>
        Reading the website, products and likely buyers · sample data
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Top bar — brand + Industry Mode pill + Scenario + Export PDF
// ─────────────────────────────────────────────────────────────────
function TopBar({ mode, setMode, scenario, setScenario, brand, onExport, exporting, onPersonalise, onCopyLink, linkCopied, onBook, theme, onToggleTheme, apiUrl, profile, loading, onEditProfile }) {
  const today = new Date().toLocaleDateString('en-US', {
    weekday: 'long', month: 'long', day: 'numeric',
  });
  const headerBg = theme === 'light' ? 'rgba(247,246,241,0.82)' : 'rgba(11,10,20,0.72)';
  return (
    <header
      className="w-full border-b sticky top-0 z-30 backdrop-blur"
      style={{ background: headerBg, borderColor: T.line }}
    >
      <div className="max-w-[1400px] mx-auto px-6 py-4 flex items-center justify-between gap-6 flex-wrap">
        <div className="flex items-center gap-4 min-w-0">
          <BrandLogo url={brand.logoUrl} name={brand.companyName} />
          <div className="min-w-0">
            <div
              className="text-[22px] leading-none tracking-tight font-semibold truncate"
              style={{ fontFamily: T.fontDisplay, letterSpacing: '-0.01em', color: T.ink }}
              data-testid="demo-brand-name"
            >
              {brand.companyName}
            </div>
            <div className="text-xs mt-1 truncate max-w-[420px]" style={{ color: T.muted }}>
              {brand.tagline || 'Sample demo workspace'} · Live demo · sample data
            </div>
          </div>
          <button
            onClick={onPersonalise}
            data-testid="personalise-btn"
            className="ml-2 hidden sm:inline-flex items-center gap-1.5 text-[11px] px-2.5 py-1 rounded-full transition-colors"
            style={{ background: T.accentSoft, color: T.accent, border: `1px solid ${T.line}`, fontWeight: 600 }}
            title="Personalise this demo to your company"
          >
            <Edit2 size={10} /> Personalise
          </button>
          {profile && <PersonalisedChip profile={profile} />}
          {profile && (
            <button onClick={onEditProfile} data-testid="edit-profile-btn"
              className="hidden sm:inline-flex items-center gap-1.5 text-[11px] px-2.5 py-1 rounded-full"
              style={{ background: T.card, color: T.ink, border: `1px solid ${T.line}`, fontWeight: 600 }}
              title="Correct products, buyers and deal size">
              <Edit2 size={10} /> Edit profile
            </button>
          )}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <ScenarioPicker scenario={scenario} setScenario={setScenario} />
          {!loading && <BusinessModelMenu mode={mode} setMode={setMode} />}
          <button
            onClick={onToggleTheme}
            data-testid="theme-toggle"
            aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
            title={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
            className="inline-flex items-center justify-center w-8 h-8 rounded-full transition-colors"
            style={{ background: T.card, color: T.ink, border: `1px solid ${T.line}` }}
          >
            {theme === 'light' ? <Moon size={14} strokeWidth={2.2} /> : <Sun size={14} strokeWidth={2.2} />}
          </button>
          <button
            onClick={onCopyLink}
            data-testid="copy-link-btn"
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium transition-colors"
            style={{ background: T.card, color: T.ink, border: `1px solid ${T.line}` }}
            title="Copy a shareable demo link with current mode, scenario, and brand"
          >
            {linkCopied
              ? <><CheckCircle2 size={12} strokeWidth={2.5} style={{ color: T.success }} /> Copied</>
              : <><Link2 size={12} strokeWidth={2.5} /> Copy link</>}
          </button>
          <RecordDemoButton brand={brand} apiUrl={apiUrl} T={T} />
          {onBook && (
            <button
              onClick={onBook}
              data-testid="demo-book-btn"
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-semibold transition-all active:scale-95"
              style={{ background: '#E06D53', color: '#fff', boxShadow: '0 4px 14px rgba(224,109,83,0.35)' }}
              title="Book a walkthrough — your personalized demo URL is included"
            >
              <CalendarClock size={12} strokeWidth={2.5} /> Book a walkthrough
            </button>
          )}
          <button
            data-testid="export-pdf-btn"
            onClick={onExport}
            disabled={exporting}
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium transition-all active:scale-95 disabled:opacity-60"
            style={{
              background: T.accentDeep, color: '#fff',
              boxShadow: '0 4px 14px rgba(124,53,220,0.28)',
              cursor: exporting ? 'wait' : 'pointer',
            }}
            aria-label="Export dashboard as PDF"
          >
            <Download size={12} strokeWidth={2.5} />
            {exporting ? 'Exporting…' : 'Export PDF'}
          </button>
          <div
            className="hidden lg:inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium"
            style={{ background: 'rgba(74,222,128,0.12)', color: T.success, border: `1px solid ${T.line}` }}
          >
            <CircleDot size={10} strokeWidth={3} /> Live demo · sample data
          </div>
        </div>
      </div>
    </header>
  );
}

function BrandLogo({ url, name }) {
  const [bad, setBad] = useState(false);
  const [wide, setWide] = useState(false);
  useEffect(() => { setBad(false); setWide(false); }, [url]);
  const box = `${wide ? 'w-24' : 'w-10'} h-10 rounded-xl shrink-0`;
  if (!url || bad) {
    return (
      <div className={`${box} flex items-center justify-center text-lg font-semibold`}
        style={{ background: T.accentDeep, color: '#fff', fontFamily: T.fontDisplay }} data-testid="brand-monogram">
        {(name || '?').trim().charAt(0).toUpperCase()}
      </div>
    );
  }
  return (
    <div className={`${box} flex items-center justify-center overflow-hidden p-1.5`}
      style={{ background: '#fff', border: `1px solid ${T.line}` }}>
      <img
        src={url}
        alt={`${name} logo`}
        className="max-w-full max-h-full object-contain"
        onLoad={(e) => {
          const { naturalWidth: w, naturalHeight: h } = e.currentTarget;
          if (w < 16 || h < 16 || w / h > 5 || h / w > 2.2) setBad(true);
          else if (w / h > 1.4) setWide(true);
        }}
        onError={() => setBad(true)}
        data-testid="brand-logo"
      />
    </div>
  );
}

function ScenarioPicker({ scenario, setScenario }) {
  const [open, setOpen] = useState(false);
  const [alignRight, setAlignRight] = useState(false);
  const btnRef = useRef(null);
  const active = SCENARIOS[scenario] || SCENARIOS.default;
  const toggle = () => {
    const r = btnRef.current?.getBoundingClientRect();
    if (r) setAlignRight(r.left + 240 > window.innerWidth - 8);
    setOpen((v) => !v);
  };
  return (
    <div className="relative" data-testid="scenario-picker">
      <button
        ref={btnRef}
        onClick={toggle}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-sm font-medium transition-colors"
        style={{ background: T.card, color: T.ink, border: `1px solid ${T.line}` }}
        data-testid="scenario-toggle"
        aria-haspopup="listbox"
        aria-expanded={open}
      >
        <span className="uppercase text-[10px] tracking-[0.14em]" style={{ color: T.muted, fontWeight: 700 }}>
          Scenario
        </span>
        <span>{active.label}</span>
        <ChevronDown size={12} strokeWidth={2.5} style={{ color: T.muted }} />
      </button>
      {open && (
        <div
          className={`absolute ${alignRight ? 'right-0' : 'left-0'} mt-1.5 rounded-xl overflow-hidden z-40`}
          style={{
            background: T.card, border: `1px solid ${T.line}`,
            boxShadow: '0 10px 30px rgba(23,24,28,0.12)', width: 240, maxWidth: 'calc(100vw - 16px)',
          }}
          data-testid="scenario-menu"
          role="listbox"
        >
          {Object.values(SCENARIOS).map((s) => {
            const on = s.key === scenario;
            return (
              <button
                key={s.key}
                onMouseDown={(e) => { e.preventDefault(); setScenario(s.key); setOpen(false); }}
                role="option"
                aria-selected={on}
                data-testid={`scenario-${s.key}`}
                className="w-full text-left px-3 py-2.5 flex items-start gap-2 text-sm transition-colors hover:opacity-90"
                style={{ color: T.ink }}
              >
                <div className="w-1.5 h-1.5 mt-2 rounded-full shrink-0" style={{ background: on ? T.accent : T.line }} />
                <div className="min-w-0">
                  <div className="font-medium">{s.label}</div>
                  <div className="text-xs" style={{ color: T.muted }}>{s.blurb}</div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

function PersonalisedChip({ profile }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative hidden sm:block" onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button
        onClick={() => setOpen((v) => !v)}
        data-testid="personalised-chip"
        className="inline-flex items-center gap-1.5 text-[11px] px-2.5 py-1 rounded-full"
        style={{ background: T.card, color: T.muted, border: `1px solid ${T.line}`, fontWeight: 600 }}
      >
        <Sparkles size={10} style={{ color: T.accent }} /> Personalised from {profile.domain}{profile.source === 'edited' ? ' · edited' : ''}
      </button>
      {open && (
        <div
          className="absolute left-0 top-full mt-2 w-[320px] rounded-xl p-4 z-50 text-xs space-y-2"
          style={{ background: T.card, border: `1px solid ${T.line}`, boxShadow: '0 12px 32px rgba(0,0,0,0.18)', color: T.ink }}
          data-testid="personalised-chip-summary"
        >
          <div className="font-semibold text-sm">{profile.name}</div>
          <div style={{ color: T.muted }}>{profile.summary}</div>
          <div><span style={{ color: T.muted }}>Industry · </span>{profile.industry_label} · {profile.business_model.toUpperCase()}</div>
          <div><span style={{ color: T.muted }}>Products · </span>{profile.products.map((p) => p.name).join(', ')}</div>
          <div><span style={{ color: T.muted }}>Buyers · </span>{profile.personas.join(', ')}</div>
          <div><span style={{ color: T.muted }}>Typical deal · </span>{money(profile.acv)} · {profile.cycle_days}-day cycle</div>
          <div><span style={{ color: T.muted }}>Pains · </span>{profile.pain_points.join('; ')}</div>
          <div className="pt-1" style={{ color: T.muted }}>
            {{ llm: 'Summarised from the public website.', edited: 'Edited by your team.' }[profile.source] || 'Website unavailable — generic industry profile.'} All figures are sample data.
          </div>
        </div>
      )}
    </div>
  );
}

const MODEL_OPTIONS = [
  { key: 'b2b', label: 'B2B', blurb: 'Selling to companies · full founder view' },
  { key: 'b2c', label: 'B2C', blurb: 'Secondary · consumer brands' },
  { key: 'hybrid', label: 'Hybrid', blurb: 'Secondary · companies and consumers' },
];

function BusinessModelMenu({ mode, setMode }) {
  const [open, setOpen] = useState(false);
  const [alignRight, setAlignRight] = useState(false);
  const btnRef = useRef(null);
  const toggle = () => {
    const r = btnRef.current?.getBoundingClientRect();
    if (r) setAlignRight(r.left + 260 > window.innerWidth - 8);
    setOpen((v) => !v);
  };
  return (
    <div className="relative" data-testid="business-model-menu">
      <button ref={btnRef} onClick={toggle} data-testid="business-model-btn"
        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs"
        style={{ background: T.card, color: T.ink, border: `1px solid ${T.line}`, fontWeight: 600 }}>
        <span style={{ color: T.muted, fontWeight: 500 }}>Business model:</span> {PERSONAS[mode].label}
        <ChevronDown size={12} />
      </button>
      {open && (
        <div className={`absolute ${alignRight ? 'right-0' : 'left-0'} mt-1.5 rounded-xl overflow-hidden z-40`}
          style={{ background: T.card, border: `1px solid ${T.line}`, boxShadow: '0 10px 30px rgba(23,24,28,0.12)', width: 260, maxWidth: 'calc(100vw - 16px)' }}
          data-testid="business-model-options">
          {MODEL_OPTIONS.map((o, i) => (
            <button key={o.key} onClick={() => { setMode(o.key); setOpen(false); }} data-testid={`mode-${o.key}`}
              data-active={o.key === mode ? 'true' : 'false'}
              className="w-full text-left px-3.5 py-2.5 flex items-start gap-2"
              style={{ background: o.key === mode ? T.accentSoft : 'transparent', borderTop: i === 1 ? `1px solid ${T.line}` : 'none' }}>
              <div className="flex-1">
                <div className="text-sm" style={{ color: T.ink, fontWeight: 600 }}>{o.label}</div>
                <div className="text-[11px]" style={{ color: T.muted }}>{o.blurb}</div>
              </div>
              {o.key === mode && <Check size={14} style={{ color: T.accent, marginTop: 3 }} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function UpcomingScreen({ title, step, items }) {
  return (
    <div className="pt-6" data-testid="upcoming-screen">
      <Card>
        <div className="uppercase text-[11px] tracking-[0.14em] mb-2" style={{ color: T.accent, fontWeight: 600 }}>
          Being built · step {step}
        </div>
        <div className="text-[22px] font-semibold" style={{ fontFamily: T.fontDisplay, color: T.ink }}>{title}</div>
        <ul className="mt-4 space-y-2 text-sm" style={{ color: T.muted }}>
          {items.map((it) => <li key={it} className="flex gap-2"><Check size={14} style={{ color: T.accent, marginTop: 3 }} />{it}</li>)}
        </ul>
      </Card>
    </div>
  );
}

function GtmScreen({ persona, mode }) {
  const [view, setView] = useState(mode === 'b2c' ? 'journey' : 'process');
  const views = mode === 'b2c' ? [['journey', 'Journey view']] : [['process', 'Process view'], ['journey', 'Journey view']];
  return (
    <div data-testid="screen-gtm">
      <div className="pt-6">
      <div className="flex items-center gap-1 rounded-full p-1 w-fit" style={{ background: T.card, border: `1px solid ${T.line}` }}>
        {views.map(([k, l]) => (
          <button key={k} onClick={() => setView(k)} data-testid={`gtm-view-${k}`}
            className="px-4 py-1.5 rounded-full text-sm"
            style={{ background: view === k ? T.accentDeep : 'transparent', color: view === k ? '#fff' : T.muted, fontWeight: 600 }}>
            {l}
          </button>
        ))}
      </div>
      </div>
      {view === 'journey' ? <JourneyScreen persona={persona} /> : <AutomationScreen persona={persona} />}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Tab bar
// ─────────────────────────────────────────────────────────────────
function TabBar({ tab, setTab, mode }) {
  return (
    <div className="w-full border-b" style={{ borderColor: T.line, background: T.canvas }}>
      <div className="max-w-[1400px] mx-auto px-6 flex items-center gap-1 overflow-x-auto">
        {tabsFor(mode).map(({ key, label, icon: Icon }) => {
          const active = tab === key;
          return (
            <button
              key={key}
              onClick={() => setTab(key)}
              data-testid={`tab-${key}`}
              className="relative px-4 py-3 text-sm inline-flex items-center gap-2 whitespace-nowrap transition-colors"
              style={{
                color: active ? T.ink : T.muted,
                fontWeight: active ? 600 : 500,
              }}
            >
              <Icon size={14} strokeWidth={2} /> {label}
              {active && (
                <span
                  className="absolute left-2 right-2 -bottom-px h-[2px] rounded-full"
                  style={{ background: T.accent }}
                />
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Shared UI primitives
// ─────────────────────────────────────────────────────────────────
function Card({ children, className = '', style = {}, padded = true, testid }) {
  return (
    <div
      data-testid={testid}
      className={`rounded-2xl ${className}`}
      style={{
        background: T.card,
        border: `1px solid ${T.line}`,
        boxShadow: '0 1px 2px rgba(23,24,28,0.04)',
        padding: padded ? 20 : 0,
        ...style,
      }}
    >
      {children}
    </div>
  );
}

function SectionTitle({ eyebrow, title, sub, right }) {
  return (
    <div className="flex items-end justify-between gap-4 mb-4 flex-wrap">
      <div>
        {eyebrow && (
          <div className="uppercase text-[11px] tracking-[0.14em] mb-2" style={{ color: T.accent, fontWeight: 600 }}>
            {eyebrow}
          </div>
        )}
        <h2
          className="text-[22px] leading-tight tracking-tight font-semibold"
          style={{ fontFamily: T.fontDisplay }}
        >
          {title}
        </h2>
        {sub && <p className="text-sm mt-1" style={{ color: T.muted }}>{sub}</p>}
      </div>
      {right}
    </div>
  );
}

function Kpi({ item }) {
  const up = item.tone === 'up';
  const Ico = up ? TrendingUp : TrendingDown;
  return (
    <Card testid={`kpi-${item.key}`} className="h-full">
      <div className="text-xs" style={{ color: T.muted, letterSpacing: '0.02em' }}>{item.label}</div>
      <div
        className="mt-2 text-[28px] leading-none font-semibold tabular-nums"
        style={{ fontFamily: T.fontDisplay, letterSpacing: '-0.01em' }}
      >
        {item.value}
      </div>
      <div className="mt-3 flex items-center gap-2 text-xs">
        <span
          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md"
          style={{ background: up ? 'rgba(74,222,128,0.15)' : 'rgba(248,113,113,0.15)', color: up ? T.success : T.danger, fontWeight: 600 }}
        >
          <Ico size={12} strokeWidth={2.5} /> {item.delta}
        </span>
        <span style={{ color: T.muted }}>{item.sub}</span>
      </div>
    </Card>
  );
}

// ─────────────────────────────────────────────────────────────────
// Screen 1 — Overview (KPIs + Sankey + top movers)
// ─────────────────────────────────────────────────────────────────
function OverviewScreen({ persona }) {
  return (
    <div className="pt-6 space-y-6" data-testid="screen-overview">
      {/* KPI grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {persona.header.kpis.map((k) => <Kpi key={k.key} item={k} />)}
      </div>

      {/* Sankey — Source → Revenue */}
      <Card padded={false}>
        <div className="p-5 pb-0">
          <SectionTitle
            eyebrow="Attribution"
            title="Source → Revenue flow"
            sub="Every acquisition path, from first touch to booked revenue."
            right={
              <div className="flex items-center gap-1.5 text-xs" style={{ color: T.muted }}>
                <Sparkles size={12} /> ARIA-attributed · last 30 days
              </div>
            }
          />
        </div>
        <div style={{ height: 460 }} data-testid="sankey-chart">
          <ResponsiveSankey
            data={persona.sankey}
            margin={{ top: 20, right: 160, bottom: 20, left: 60 }}
            align="justify"
            colors={T.chartPalette}
            nodeOpacity={1}
            nodeThickness={14}
            nodeInnerPadding={3}
            nodeSpacing={16}
            nodeBorderWidth={0}
            nodeBorderRadius={3}
            linkOpacity={0.35}
            linkHoverOpacity={0.6}
            linkContract={2}
            enableLinkGradient
            labelPosition="outside"
            labelPadding={12}
            labelTextColor={T.ink}
            theme={{
              labels: { text: { fontFamily: T.fontUi, fontSize: 12, fontWeight: 500 } },
              tooltip: { container: { fontFamily: T.fontUi, fontSize: 12 } },
            }}
          />
        </div>
      </Card>

      {/* Two-up: revenue trend + top movers */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2">
          <SectionTitle eyebrow="Revenue" title="Trailing 30 days"
            sub={persona.header.revenue30
              ? (persona.key === 'b2b'
                ? `Daily booked ARR · ${money(persona.header.revenue30)} in the last 30 days of this quarter's ${money(persona.header.totalRev)}.`
                : `Daily booked revenue · ${money(persona.header.revenue30)} total, matching Revenue (30d).`)
              : 'Daily booked revenue.'} />
          <div style={{ height: 220 }}>
            <ResponsiveContainer>
              <AreaChart data={persona.header.revenueSpark}>
                <defs>
                  <linearGradient id="revfill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={T.accent} stopOpacity={0.24} />
                    <stop offset="100%" stopColor={T.accent} stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke={T.line} strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="day" tick={{ fill: T.muted, fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: T.muted, fontSize: 11 }} axisLine={false} tickLine={false} width={44} />
                <Tooltip
                  contentStyle={{ fontFamily: T.fontUi, fontSize: 12, borderRadius: 8, border: `1px solid ${T.line}`, background: T.card, color: T.ink }}
                  formatter={(v) => [`$${Number(v).toLocaleString()}`, 'Revenue']}
                  labelFormatter={(l) => (typeof l === 'number' ? `Day ${l}` : l)}
                />
                <Area type="monotone" dataKey="value" stroke={T.accent} strokeWidth={2} fill="url(#revfill)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <SectionTitle eyebrow="Top channels" title={persona.key === 'b2b' ? 'This quarter' : 'Last 30 days'} />
          <ul className="space-y-3">
            {persona.channels.slice(0, 5).map((c, i) => (
              <li key={c.name} className="flex items-center justify-between text-sm">
                <div className="flex items-center gap-3 min-w-0">
                  <div
                    className="w-1.5 h-8 rounded-full shrink-0"
                    style={{ background: T.chartPalette[i % T.chartPalette.length] }}
                  />
                  <div className="min-w-0">
                    <div className="font-medium truncate">{c.name}</div>
                    <div className="text-xs" style={{ color: T.muted }}>ROAS {c.roas} · {c.orders} conv</div>
                  </div>
                </div>
                <div className="tabular-nums font-medium">${Number(c.revenue).toLocaleString()}</div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Screen 2 — Channel & Ad Performance
// ─────────────────────────────────────────────────────────────────
function ChannelsScreen({ persona }) {
  const barData = persona.channels.map((c) => ({
    name: c.name,
    Spend: c.spend,
    Revenue: c.revenue,
  }));

  return (
    <div className="pt-6 space-y-6" data-testid="screen-channels">
      <SectionTitle
        eyebrow="Acquisition"
        title="Channel & ad performance"
        sub="Spend, revenue, ROAS and CAC by channel."
      />

      <Card>
        <div style={{ height: 320 }}>
          <ResponsiveContainer>
            <BarChart data={barData} barGap={4}>
              <CartesianGrid stroke={T.line} strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" tick={{ fill: T.muted, fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: T.muted, fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v) => `$${(v/1000).toFixed(0)}k`} />
              <Tooltip
                contentStyle={{ fontFamily: T.fontUi, fontSize: 12, borderRadius: 8, border: `1px solid ${T.line}`, background: T.card, color: T.ink }}
                formatter={(v) => `$${Number(v).toLocaleString()}`}
              />
              <Legend wrapperStyle={{ fontFamily: T.fontUi, fontSize: 12 }} />
              <Bar dataKey="Spend" fill={T.chartPalette[2]} radius={[6, 6, 0, 0]} />
              <Bar dataKey="Revenue" fill={T.accent} radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card padded={false}>
        <table className="w-full text-sm" data-testid="channels-table">
          <thead>
            <tr style={{ borderBottom: `1px solid ${T.line}` }}>
              {['Channel', 'Spend', 'Revenue', 'ROAS', 'CAC', 'Conversions'].map((h) => (
                <th
                  key={h}
                  className="text-left px-5 py-3 text-[11px] uppercase tracking-[0.12em]"
                  style={{ color: T.muted, fontWeight: 600 }}
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {persona.channels.map((c, i) => (
              <tr key={c.name} style={{ borderBottom: `1px solid ${T.line}` }}>
                <td className="px-5 py-3 font-medium">
                  <span
                    className="inline-block w-1.5 h-1.5 rounded-full mr-2 align-middle"
                    style={{ background: T.chartPalette[i % T.chartPalette.length] }}
                  />
                  {c.name}
                </td>
                <td className="px-5 py-3 tabular-nums">${c.spend.toLocaleString()}</td>
                <td className="px-5 py-3 tabular-nums font-medium">${c.revenue.toLocaleString()}</td>
                <td className="px-5 py-3 tabular-nums" style={{ color: T.accent, fontWeight: 600 }}>{c.roas}</td>
                <td className="px-5 py-3 tabular-nums">{c.cac === 0 ? '—' : `$${c.cac}`}</td>
                <td className="px-5 py-3 tabular-nums">{c.orders}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Screen 3 — Journey (32-touchpoint timeline)
// ─────────────────────────────────────────────────────────────────
function JourneyScreen({ persona }) {
  const stages = useMemo(() => {
    const map = new Map();
    persona.journey.forEach((t) => {
      if (!map.has(t.stage)) map.set(t.stage, []);
      map.get(t.stage).push(t);
    });
    return Array.from(map.entries()).map(([k, v]) => ({ stage: k, items: v }));
  }, [persona]);

  return (
    <div className="pt-6 space-y-6" data-testid="screen-journey">
      <SectionTitle
        eyebrow="Account journey"
        title={persona.journeyAccount ? `${persona.key === 'b2c' ? persona.journeyAccount.name : persona.journeyAccount.company} · 32 touchpoints, first touch to advocacy` : '32 touchpoints, first touch to advocacy'}
        sub={persona.cycle
          ? `${persona.key === 'b2c' ? persona.journeyAccount.company : `${persona.journeyAccount.name} (${persona.journeyAccount.role})`}. ${persona.key === 'b2c' ? 'First purchase' : 'Contract signed'} on day ${persona.cycle} — the same ${persona.cycle}-day median cycle shown on the Command Center.`
          : 'Every signal ARIA reads or emits across the buyer path.'}
      />

      <Card>
        <div className="flex items-center gap-3 flex-wrap text-xs mb-4">
          {stages.map((s, i) => (
            <div key={s.stage} className="inline-flex items-center gap-2">
              <span
                className="inline-block w-2.5 h-2.5 rounded-full"
                style={{ background: T.chartPalette[i % T.chartPalette.length] }}
              />
              <span style={{ color: T.muted }}>{s.stage} · {s.items.length}</span>
            </div>
          ))}
        </div>

        <div className="space-y-6">
          {stages.map((s, si) => (
            <div key={s.stage}>
              <div
                className="uppercase text-[11px] tracking-[0.14em] mb-3"
                style={{ color: T.accent, fontWeight: 600 }}
              >
                {s.stage}
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-2">
                {s.items.map((t) => (
                  <div
                    key={t.idx}
                    className="rounded-xl px-3 py-2.5 flex items-start gap-3"
                    style={{ background: T.canvas, border: `1px solid ${t.isClose ? T.accent : T.line}` }}
                    data-testid={`touchpoint-${t.idx}`}
                  >
                    <div
                      className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0 text-[11px] font-semibold tabular-nums"
                      style={{ background: T.accentSoft, color: T.accent }}
                    >
                      {t.idx}
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-medium truncate">{t.name}</div>
                      <div className="text-xs mt-0.5 flex items-center gap-1.5" style={{ color: T.muted }}>
                        <span>{t.channel}</span>
                        <span>·</span>
                        <span>day +{t.dayOffset}</span>
                        {t.date && <><span>·</span><span>{t.date}</span></>}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Screen 4 — Automation
// ─────────────────────────────────────────────────────────────────
function AutomationScreen({ persona }) {
  const flow = persona.automationFlow || AUTOMATION_FLOWS[persona.key];

  return (
    <div className="pt-6 space-y-6" data-testid="screen-automation">
      <SectionTitle
        eyebrow="Automation"
        title="Flows currently running"
        sub="ARIA-managed sequences with live volumes and outcomes."
      />

      {/* Flow builder */}
      <Card>
        <SectionTitle
          eyebrow="Flow"
          title={flow.title}
          right={
            <div className="inline-flex items-center gap-2 text-xs px-2.5 py-1 rounded-full"
              style={{ background: 'rgba(74,222,128,0.15)', color: T.success, fontWeight: 600 }}>
              <Play size={11} strokeWidth={3} /> Running
            </div>
          }
        />
        <FlowCanvas flow={flow} />
      </Card>

      {/* Automation list */}
      <Card padded={false}>
        <table className="w-full text-sm">
          <thead>
            <tr style={{ borderBottom: `1px solid ${T.line}` }}>
              {['Automation', 'Status', 'Sent', 'Opened', 'Clicked', 'Revenue', ''].map((h) => (
                <th key={h} className="text-left px-5 py-3 text-[11px] uppercase tracking-[0.12em]"
                    style={{ color: T.muted, fontWeight: 600 }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {persona.automations.map((a) => {
              const live = a.status === 'live';
              return (
                <tr key={a.id} style={{ borderBottom: `1px solid ${T.line}` }} data-testid={`auto-${a.id}`}>
                  <td className="px-5 py-3 font-medium">{a.name}</td>
                  <td className="px-5 py-3">
                    <span className="inline-flex items-center gap-1.5 text-xs px-2 py-1 rounded-full"
                      style={{
                        background: live ? 'rgba(74,222,128,0.15)' : T.canvas,
                        color: live ? T.success : T.muted,
                        fontWeight: 600,
                      }}>
                      {live ? <Play size={10} strokeWidth={3} /> : <Pause size={10} strokeWidth={3} />}
                      {live ? 'Live' : 'Draft'}
                    </span>
                  </td>
                  <td className="px-5 py-3 tabular-nums">{a.sent.toLocaleString()}</td>
                  <td className="px-5 py-3 tabular-nums">{a.opened}</td>
                  <td className="px-5 py-3 tabular-nums">{a.clicked}</td>
                  <td className="px-5 py-3 tabular-nums font-medium" style={{ color: T.accent }}>{a.revenue}</td>
                  <td className="px-5 py-3 text-right">
                    <ChevronRight size={14} style={{ color: T.muted }} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

function FlowCanvas({ flow }) {
  const W = 1080, H = 200;
  const nodeW = 132, nodeH = 56;
  const nodeById = Object.fromEntries(flow.nodes.map((n) => [n.id, n]));
  const style = (type) => ({
    trigger: { bg: T.accentDeep,             fg: '#fff',   border: T.accentDeep },
    action:  { bg: T.card,                   fg: T.ink,    border: T.line },
    wait:    { bg: T.canvas,                 fg: T.muted,  border: T.line },
    branch:  { bg: 'rgba(251,191,36,0.12)',  fg: T.warn,   border: 'rgba(251,191,36,0.35)' },
    end:     { bg: 'rgba(74,222,128,0.12)',  fg: T.success,border: 'rgba(74,222,128,0.35)' },
  }[type] || { bg: T.card, fg: T.ink, border: T.line });

  return (
    <div className="overflow-x-auto -mx-2 px-2" data-testid="flow-canvas">
      <svg width={W + nodeW} height={H} style={{ minWidth: W + nodeW }}>
        {/* edges */}
        {flow.edges.map((e, i) => {
          const a = nodeById[e.from], b = nodeById[e.to];
          const x1 = a.x + nodeW, y1 = a.y + nodeH / 2;
          const x2 = b.x,          y2 = b.y + nodeH / 2;
          const mx = (x1 + x2) / 2;
          const d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
          return (
            <g key={i}>
              <path d={d} fill="none" stroke={T.line} strokeWidth={1.5} />
              {e.label && (
                <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 4} textAnchor="middle"
                  fontSize="10" fontFamily={T.fontUi} fill={T.muted}>
                  {e.label}
                </text>
              )}
            </g>
          );
        })}
        {/* nodes */}
        {flow.nodes.map((n) => {
          const s = style(n.type);
          return (
            <g key={n.id} transform={`translate(${n.x}, ${n.y})`}>
              <rect width={nodeW} height={nodeH} rx="10" fill={s.bg} stroke={s.border} />
              <text x="12" y="20" fontSize="11" fontFamily={T.fontUi} fill={s.fg} fontWeight="600">
                {n.label}
              </text>
              <text x="12" y="38" fontSize="10" fontFamily={T.fontUi} fill={s.fg} opacity="0.75">
                {n.sub}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Screen 5 — Revenue & Outcomes
// ─────────────────────────────────────────────────────────────────
function RevenueScreen({ persona }) {
  return (
    <div className="pt-6 space-y-6" data-testid="screen-revenue">
      <SectionTitle
        eyebrow="Outcomes"
        title="Revenue & retention"
        sub="Cohort retention, LTV expansion, and product mix."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Cohort */}
        <Card className="lg:col-span-2" padded={false}>
          <div className="p-5 pb-3">
            <SectionTitle eyebrow="Cohort" title={persona.revenue.cohortUnit === 'quarter' ? 'Retention by quarter since first purchase' : 'Retention by month'} />
          </div>
          <table className="w-full text-sm" data-testid="cohort-table">
            <thead>
              <tr style={{ borderTop: `1px solid ${T.line}`, borderBottom: `1px solid ${T.line}` }}>
                <th className="text-left px-5 py-2 text-[11px] uppercase tracking-[0.12em]" style={{ color: T.muted }}>Cohort</th>
                {(persona.revenue.cohortUnit === 'quarter' ? ['Q0', 'Q+1', 'Q+2', 'Q+3', 'Q+4', 'Q+5'] : ['M0', 'M1', 'M2', 'M3', 'M4', 'M5']).map((h) => (
                  <th key={h} className="text-center px-3 py-2 text-[11px] uppercase tracking-[0.12em]" style={{ color: T.muted }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {persona.revenue.cohorts.map((row) => (
                <tr key={row.cohort} style={{ borderBottom: `1px solid ${T.line}` }}>
                  <td className="px-5 py-2 font-medium">{row.cohort}</td>
                  {[row.m0, row.m1, row.m2, row.m3, row.m4, row.m5].map((v, i) => (
                    <td key={i} className="text-center px-3 py-2">
                      {v === null || v === undefined ? (
                        <span style={{ color: T.line }}>—</span>
                      ) : (
                        <span
                          className="inline-block px-2 py-1 rounded-md tabular-nums text-xs font-medium"
                          style={{
                            background: `rgba(164,111,232,${Math.min(0.85, v / 100)})`,
                            color: v > 45 ? '#0B0A14' : T.ink,
                          }}
                        >
                          {v}%
                        </span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        {/* LTV curve */}
        <Card>
          <SectionTitle eyebrow="LTV" title="Customer lifetime value" />
          <div style={{ height: 240 }}>
            <ResponsiveContainer>
              <LineChart data={persona.revenue.ltvCurve}>
                <CartesianGrid stroke={T.line} strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="day" tick={{ fill: T.muted, fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: T.muted, fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v) => `$${v >= 1000 ? (v/1000).toFixed(0) + 'k' : v}`} />
                <Tooltip
                  contentStyle={{ fontFamily: T.fontUi, fontSize: 12, borderRadius: 8, border: `1px solid ${T.line}`, background: T.card, color: T.ink }}
                  formatter={(v) => `$${Number(v).toLocaleString()}`}
                  labelFormatter={(l) => `Day ${l}`}
                />
                <Line type="monotone" dataKey="ltv" stroke={T.accent} strokeWidth={2.5} dot={{ r: 3, fill: T.accent }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Products */}
      <Card padded={false}>
        <div className="p-5 pb-3">
          <SectionTitle eyebrow="Mix" title="Top products / plans" />
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr style={{ borderTop: `1px solid ${T.line}`, borderBottom: `1px solid ${T.line}` }}>
              {['Product', 'Units', 'Revenue', 'Margin'].map((h) => (
                <th key={h} className="text-left px-5 py-2 text-[11px] uppercase tracking-[0.12em]" style={{ color: T.muted }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {persona.revenue.products.map((p, i) => (
              <tr key={p.name} style={{ borderBottom: `1px solid ${T.line}` }}>
                <td className="px-5 py-3 font-medium">
                  <span
                    className="inline-block w-1.5 h-1.5 rounded-full mr-2 align-middle"
                    style={{ background: T.chartPalette[i % T.chartPalette.length] }}
                  />
                  {p.name}
                </td>
                <td className="px-5 py-3 tabular-nums">{p.units.toLocaleString()}</td>
                <td className="px-5 py-3 tabular-nums font-medium">{p.revenue}</td>
                <td className="px-5 py-3 tabular-nums" style={{ color: T.accent, fontWeight: 600 }}>{p.margin}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────
// Screen 6 — Data Health
// ─────────────────────────────────────────────────────────────────
function HealthScreen({ persona }) {
  return (
    <div className="pt-6 space-y-6" data-testid="screen-health">
      <SectionTitle
        eyebrow="Foundation"
        title="Data health"
        sub="Freshness, completeness, and integration status."
        right={
          <div className="text-sm" style={{ color: T.muted }}>
            Overall <span className="font-semibold" style={{ color: T.accent }}>{persona.dataHealth.overall}%</span>
          </div>
        }
      />

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {persona.dataHealth.dials.map((d) => (
          <Card key={d.label} testid={`health-${d.label}`}>
            <div className="flex items-center gap-4">
              <HealthDial value={d.health} />
              <div className="min-w-0">
                <div className="text-sm font-semibold truncate">{d.label}</div>
                <div className="text-xs mt-0.5 flex items-center gap-1.5" style={{ color: T.muted }}>
                  <Clock size={11} /> Synced {d.sync}
                </div>
                <div className="text-xs mt-1.5 flex items-center gap-1.5"
                  style={{ color: d.health >= 90 ? T.success : d.health >= 80 ? T.warn : T.danger }}>
                  {d.health >= 90 ? <CheckCircle2 size={12} /> : <AlertTriangle size={12} />}
                  {d.note}
                </div>
              </div>
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <SectionTitle eyebrow="Recommendations" title="Next best actions" />
        <ul className="space-y-3 text-sm">
          {persona.dataHealth.dials
            .filter((d) => d.health < 95)
            .slice(0, 4)
            .map((d, i) => (
              <li key={i} className="flex items-start gap-3">
                <ArrowUpRight size={16} style={{ color: T.accent, marginTop: 2 }} />
                <div>
                  <span className="font-medium">Refresh {d.label}</span>
                  <span style={{ color: T.muted }}> — {d.note}. Reconnecting takes under 30 seconds.</span>
                </div>
              </li>
            ))}
          {persona.dataHealth.dials.filter((d) => d.health < 95).length === 0 && (
            <li className="text-sm" style={{ color: T.muted }}>All integrations are healthy. Nothing to fix.</li>
          )}
        </ul>
      </Card>
    </div>
  );
}

function HealthDial({ value }) {
  const size = 56, stroke = 6, r = (size - stroke) / 2, c = 2 * Math.PI * r;
  const dash = (value / 100) * c;
  const color = value >= 90 ? T.success : value >= 80 ? T.warn : T.danger;
  return (
    <svg width={size} height={size} className="shrink-0" style={{ transform: 'rotate(-90deg)' }}>
      <circle cx={size/2} cy={size/2} r={r} fill="none" stroke={T.line} strokeWidth={stroke} />
      <circle cx={size/2} cy={size/2} r={r} fill="none" stroke={color} strokeWidth={stroke}
        strokeDasharray={`${dash} ${c}`} strokeLinecap="round" />
      <text
        x={size/2} y={size/2}
        textAnchor="middle" dominantBaseline="central"
        fontSize="12" fontWeight="700" fill={T.ink}
        fontFamily={T.fontUi}
        transform={`rotate(90 ${size/2} ${size/2})`}
      >
        {value}
      </text>
    </svg>
  );
}
