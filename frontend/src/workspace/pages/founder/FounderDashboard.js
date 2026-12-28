import React, { useCallback, useEffect, useState } from 'react';
import { NavLink, Navigate, useParams, useSearchParams } from 'react-router-dom';
import api from '../../../config/api';
import { RecordsDrawer, V, Loading, ErrorBox } from './ui';
import TodayTab from './TodayTab';
import ChannelsTab from './ChannelsTab';
import PipelineTab from './PipelineTab';
import SourcesTab from './SourcesTab';
import JourneyTab from './JourneyTab';
import ReportsTab from './ReportsTab';

const LABELS = { today: 'Today', channels: 'Channels', pipeline: 'Pipeline', journey: 'Journey', sources: 'Sources', reports: 'Email reports' };
const PAGES = { today: TodayTab, channels: ChannelsTab, pipeline: PipelineTab, journey: JourneyTab, sources: SourcesTab, reports: ReportsTab };

function SetupBanner({ ctx }) {
  if (ctx.settings.timezone_confirmed && ctx.settings.enabled) return null;
  const msg = !ctx.settings.timezone_confirmed
    ? `Time zone is set to ${ctx.settings.timezone} but not confirmed. Confirm or change it on the Sources tab before turning the dashboard on.`
    : 'The founder dashboard is off for this workspace. Turn it on from the Sources tab.';
  return (
    <div role="status" data-testid="founder-setup-banner" className="mb-6 rounded-xl px-4 py-3 text-sm"
      style={{ border: `1px solid ${V.coral}`, color: V.ink }}>
      <span aria-hidden style={{ color: V.coral }}>◷ </span>{msg}
    </div>
  );
}

export default function FounderDashboard() {
  const { tab = 'today' } = useParams();
  const [ctx, setCtx] = useState(null);
  const [error, setError] = useState(null);
  const [params, setParams] = useSearchParams();
  const [records, setRecords] = useState(null);
  const [badge, setBadge] = useState(null);
  const closeRecords = useCallback(() => setRecords(null), []);
  const stored = params.get('view') || sessionStorage.getItem('fd_view');
  const view = ctx?.mode === 'hybrid' ? (['combined', 'b2b', 'b2c'].includes(stored) ? stored : 'combined') : null;
  const setView = (v) => { sessionStorage.setItem('fd_view', v); setParams({ view: v }, { replace: true }); };
  useEffect(() => {
    api.get('/api/founder/context', { params: { view: stored || undefined } }).then((r) => setCtx(r.data))
      .catch((e) => setError(e.response?.data?.detail || e.message));
  }, []);
  if (error) return <div className="p-6"><ErrorBox error={error} testid="founder-error" /></div>;
  if (!ctx) return <div className="p-6"><Loading testid="founder-loading" /></div>;
  if (!ctx.tabs.includes(tab) || (tab === 'journey' && view === 'b2c')) return <Navigate to={`/app/founder/today${view ? `?view=${view}` : ''}`} replace />;
  if (!ctx.settings.enabled && !ctx.can_edit) {
    return <div className="p-6" data-testid="founder-off"><ErrorBox error="The founder dashboard is not turned on for this workspace." testid="founder-off-box" /></div>;
  }
  const Page = PAGES[tab];
  return (
    <div className="min-h-full px-4 py-6 md:px-8 md:py-8" style={{ background: V.bg, color: V.ink }} data-testid="founder-dashboard">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <nav className="flex flex-wrap gap-1" aria-label="Founder dashboard tabs">
          {ctx.tabs.filter((t) => !(t === 'journey' && view === 'b2c')).map((t) => (
            <NavLink key={t} to={`/app/founder/${t}${view ? `?view=${view}` : ''}`} data-testid={`founder-tab-${t}`}
              className="rounded-full px-4 py-1.5 text-sm transition-colors"
              style={({ isActive }) => ({ background: isActive ? V.primary : 'transparent', color: isActive ? 'var(--theme-bg)' : V.muted, border: `1px solid ${isActive ? V.primary : V.line}` })}>
              {LABELS[t]}
              {t === 'today' && (badge ?? ctx.decisions_count) > 0 && <span data-testid="founder-today-badge" className="ml-2 rounded-full px-1.5 text-xs font-semibold" style={{ background: V.coral, color: '#fff' }} aria-label={`${badge ?? ctx.decisions_count} decisions waiting`}>{badge ?? ctx.decisions_count}</span>}
            </NavLink>))}
        </nav>
        <div className="flex items-center gap-3">
          {ctx.is_demo && <span data-testid="founder-sample-label" className="rounded-full px-3 py-1 text-xs font-medium" style={{ border: `1px dashed ${V.muted}`, color: V.muted }}>Sample data</span>}
          {ctx.mode === 'hybrid' && (
            <div role="group" aria-label="Business view" className="flex rounded-full p-0.5" style={{ border: `1px solid ${V.line}` }}>
              {[['combined', 'Combined'], ['b2b', 'B2B'], ['b2c', 'B2C']].map(([k, l]) => (
                <button key={k} type="button" onClick={() => setView(k)} aria-pressed={view === k} data-testid={`founder-view-${k}`}
                  className="rounded-full px-3 py-1 text-xs" style={{ background: view === k ? V.primary : 'transparent', color: view === k ? 'var(--theme-bg)' : V.muted }}>{l}</button>))}
            </div>
          )}
        </div>
      </div>
      <SetupBanner ctx={ctx} />
      <Page view={view} ctx={ctx} openRecords={setRecords} onCount={setBadge} />
      <RecordsDrawer open={records} view={view} onClose={closeRecords} />
    </div>
  );
}

export function FounderLanding({ fallback }) {
  const [dest, setDest] = useState(undefined);
  useEffect(() => {
    if (sessionStorage.getItem('fd_landed')) { setDest(null); return; }
    api.get('/api/founder/context')
      .then((r) => { sessionStorage.setItem('fd_landed', '1'); return r; })
      .then((r) => setDest(r.data.settings.enabled && ['owner', 'admin'].includes(r.data.role) ? '/app/founder/today' : null))
      .catch(() => setDest(null));
  }, []);
  if (dest === undefined) return null;
  return dest ? <Navigate to={dest} replace /> : fallback;
}
