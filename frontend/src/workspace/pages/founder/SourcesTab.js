import React, { useState } from 'react';
import { toast } from 'sonner';
import api from '../../../config/api';
import { Card, Title, V, Loading, ErrorBox, useFounder } from './ui';
import { ImportPanel } from './ImportPanel';
import { HubSpotCard } from './HubSpotCard';

const TRUST = { exact: 'Exact', judged: 'Judged', estimated: 'Estimated' };
const ago = (iso) => (iso ? new Date(iso).toLocaleString() : 'never');

function Definitions({ metrics, onChanged }) {
  const [editing, setEditing] = useState(null);
  const approve = async (m) => {
    try { await api.post(`/api/founder/definitions/${m.metric}/approve`, null, { params: { version: m.version } }); toast.success('Definition approved'); onChanged(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not approve'); }
  };
  const save = async () => {
    try { await api.post(`/api/founder/definitions/${editing.metric}`, { meaning: editing.meaning, source_priority: [] }); toast.success('New version saved. Approve it to use it.'); setEditing(null); onChanged(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not save'); }
  };
  return (
    <Card testid="sources-definitions" className="mb-6">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>One definition for every number</h2>
      <div className="mt-3 overflow-x-auto"><table className="w-full text-sm">
        <thead><tr style={{ color: V.muted }}>{['Number', 'What it means', 'Comes from', 'Trust', 'Last checked', 'Approval'].map((h) => <th key={h} className="py-2 pr-4 text-left font-medium">{h}</th>)}</tr></thead>
        <tbody>{metrics.map((m) => (
          <tr key={m.metric} data-testid={`definition-${m.metric}`} style={{ borderTop: `1px solid ${V.line}` }}>
            <td className="py-3 pr-4 font-medium whitespace-nowrap">{m.metric.replace(/_/g, ' ')} <span style={{ color: V.muted }}>v{m.version}</span></td>
            <td className="py-3 pr-4 min-w-[240px]">{editing?.metric === m.metric
              ? <textarea value={editing.meaning} onChange={(e) => setEditing({ ...editing, meaning: e.target.value })} rows={3} data-testid={`definition-${m.metric}-input`}
                  className="w-full rounded px-2 py-1" style={{ background: V.bg, border: `1px solid ${V.line}`, color: V.ink }} />
              : m.meaning}</td>
            <td className="py-3 pr-4">{m.sources.map((s) => s.name).join(', ')}</td>
            <td className="py-3 pr-4">{TRUST[m.trust]}</td>
            <td className="py-3 pr-4 whitespace-nowrap">{ago(m.last_checked_at)}</td>
            <td className="py-3 pr-4 whitespace-nowrap">
              {m.approved_by ? <span>✓ {m.approved_by}</span>
                : <button type="button" onClick={() => approve(m)} data-testid={`definition-${m.metric}-approve`} className="rounded-full px-3 py-1" style={{ border: `1px solid ${V.primary}`, color: V.primary }}>Approve</button>}
              {editing?.metric === m.metric
                ? <button type="button" onClick={save} data-testid={`definition-${m.metric}-save`} className="ml-2 underline">Save as new version</button>
                : <button type="button" onClick={() => setEditing({ metric: m.metric, meaning: m.meaning })} data-testid={`definition-${m.metric}-edit`} className="ml-2 underline" style={{ color: V.muted }}>Change</button>}
            </td>
          </tr>))}</tbody>
      </table></div>
    </Card>
  );
}

function Settings({ settings, onChanged, today }) {
  const [tz, setTz] = useState(settings.timezone);
  const [month, setMonth] = useState((today || '').slice(0, 7));
  const [amount, setAmount] = useState('');
  const post = async (body, ok) => {
    try { await api.post('/api/founder/settings', body); toast.success(ok); onChanged(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not save'); }
  };
  const target = async () => {
    try { await api.post('/api/founder/targets', { month, amount }); toast.success('Target saved'); onChanged(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not save target'); }
  };
  const field = { background: V.bg, border: `1px solid ${V.line}`, color: V.ink };
  return (
    <Card testid="sources-settings" className="mb-6">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>Workspace settings</h2>
      <div className="mt-3 grid gap-4 md:grid-cols-3 text-sm">
        <div>
          <label htmlFor="fd-tz" className="block" style={{ color: V.muted }}>Time zone {settings.timezone_confirmed ? '(confirmed)' : '(not confirmed)'}</label>
          <input id="fd-tz" value={tz} onChange={(e) => setTz(e.target.value)} data-testid="settings-timezone" className="mt-1 w-full rounded px-2 py-1" style={field} />
          <button type="button" onClick={() => post({ timezone: tz, confirm_timezone: true }, 'Time zone confirmed')} data-testid="settings-timezone-confirm"
            className="mt-2 rounded-full px-3 py-1" style={{ border: `1px solid ${V.primary}`, color: V.primary }}>Confirm time zone</button>
        </div>
        <div>
          <label className="block" style={{ color: V.muted }}>Revenue target</label>
          <div className="mt-1 flex gap-2">
            <input value={month} onChange={(e) => setMonth(e.target.value)} aria-label="Month" data-testid="settings-target-month" className="w-28 rounded px-2 py-1" style={field} />
            <input value={amount} onChange={(e) => setAmount(e.target.value)} aria-label="Amount" placeholder="6000000" data-testid="settings-target-amount" className="w-full rounded px-2 py-1" style={field} />
          </div>
          <button type="button" onClick={target} data-testid="settings-target-save" className="mt-2 rounded-full px-3 py-1" style={{ border: `1px solid ${V.line}` }}>Save target</button>
        </div>
        <div>
          <p style={{ color: V.muted }}>Founder dashboard is {settings.enabled ? 'on' : 'off'} for this workspace.</p>
          <button type="button" onClick={() => post({ enabled: !settings.enabled }, settings.enabled ? 'Turned off' : 'Turned on')} data-testid="settings-enable"
            className="mt-2 rounded-full px-3 py-1" style={{ border: `1px solid ${V.line}` }}>{settings.enabled ? 'Turn off' : 'Turn on'}</button>
          {!settings.timezone_confirmed && <p className="mt-1 text-xs" style={{ color: V.coral }}>Confirm the time zone first.</p>}
        </div>
      </div>
    </Card>
  );
}

export default function SourcesTab({ ctx }) {
  const { loading, data, error, reload } = useFounder('sources');
  const [syncing, setSyncing] = useState(false);
  if (loading) return <Loading testid="sources-loading" />;
  if (error) return <ErrorBox error={error} onRetry={reload} testid="sources-error" />;
  const sync = async () => {
    setSyncing(true);
    try { await api.post('/api/founder/sync'); toast.success('Synced and recalculated'); reload(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Sync failed'); } finally { setSyncing(false); }
  };
  const exportAll = async () => {
    const r = await api.get('/api/founder/export', { responseType: 'blob' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(r.data); a.download = 'founder_dashboard_export.json'; a.click();
  };
  return (
    <div data-testid="sources-tab">
      <Title testid="sources-title" sub="When two tools disagree, this page says which figure ARIA uses and why.">{data.title}</Title>
      {data.disagreements.length > 0 && (
        <Card testid="sources-disagreements" className="mb-6">
          <h2 className="text-lg" style={{ fontFamily: V.display }}>Where your tools disagree</h2>
          <ul>{data.disagreements.map((d, i) => (
            <li key={i} className="py-3" style={{ borderTop: `1px solid ${V.line}` }} data-testid={`disagreement-${i}`}>
              <p className="font-medium"><span aria-hidden style={{ color: V.coral }}>≠ </span>{d.metric}: {d.source} says {d.source_display || d.source_total}. ARIA counts {d.aria_display || d.aria_total}.</p>
              <p className="text-sm" style={{ color: V.muted }}>{d.reason || 'No reason recorded yet.'}</p>
            </li>))}</ul>
        </Card>
      )}
      <HubSpotCard isDemo={ctx.is_demo} />
      <Definitions metrics={data.metrics} onChanged={reload} />
      <Card testid="sources-syncs" className="mb-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg" style={{ fontFamily: V.display }}>Sync status</h2>
          <div className="flex gap-2">
            <button type="button" onClick={sync} disabled={syncing} data-testid="sources-sync-now" className="rounded-full px-4 py-1.5 text-sm font-medium disabled:opacity-50" style={{ background: V.primary, color: 'var(--theme-bg)' }}>{syncing ? 'Syncing…' : 'Sync now'}</button>
            {ctx.can_export_all && <button type="button" onClick={exportAll} data-testid="sources-export-all" className="rounded-full px-4 py-1.5 text-sm" style={{ border: `1px solid ${V.line}` }}>Export workspace</button>}
          </div>
        </div>
        {data.syncs.length === 0 && <p className="mt-2 text-sm" style={{ color: V.muted }}>Nothing connected or imported yet.</p>}
        <ul className="mt-2">{data.syncs.map((s) => (
          <li key={s.source} className="py-2 text-sm" style={{ borderTop: `1px solid ${V.line}` }} data-testid={`sync-${s.source.replace(/\W+/g, '-')}`}>
            <strong>{s.source}</strong> · last good {ago(s.last_good)} {s.stale && <span style={{ color: V.coral }}>◷ out of date</span>}
            {s.last_error && <span style={{ color: V.coral }}> · ⚠ {s.last_error}</span>}
          </li>))}</ul>
      </Card>
      <Settings settings={data.settings} onChanged={reload} today={ctx.today} />
      <ImportPanel imports={data.imports} onChanged={reload} />
    </div>
  );
}
