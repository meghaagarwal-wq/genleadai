import React, { useState } from 'react';
import { toast } from 'sonner';
import api from '../../../config/api';
import { Card, V } from './ui';

const field = { background: V.bg, border: `1px solid ${V.line}`, color: V.ink };
const when = (iso) => (iso ? new Date(iso).toLocaleString() : 'never');

function Connect({ onDone }) {
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const connect = async () => {
    setBusy(true);
    try {
      const r = await api.post('/api/founder/hubspot/connect', { token });
      setToken('');
      const s = r.data.sync;
      s.ok ? toast.success(`HubSpot connected. ${s.deals_saved} deals read.`) : toast.error(s.error);
      onDone();
    } catch (e) { toast.error(e.response?.data?.detail || 'Could not connect HubSpot'); } finally { setBusy(false); }
  };
  return (
    <div className="mt-3 text-sm">
      <p style={{ color: V.muted }}>In HubSpot, create a private app with only these read permissions: <code>crm.objects.deals.read</code>, <code>crm.objects.contacts.read</code>, <code>crm.objects.companies.read</code>. Paste its access token here. ARIA only reads; it never changes anything in HubSpot.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <input type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} placeholder="pat-…"
          aria-label="HubSpot access token" data-testid="hubspot-token-input" className="min-w-[260px] flex-1 rounded px-3 py-1.5" style={field} />
        <button type="button" onClick={connect} disabled={busy || token.trim().length < 10} data-testid="hubspot-connect"
          className="rounded-full px-4 py-1.5 font-medium disabled:opacity-50" style={{ background: V.primary, color: 'var(--theme-bg)' }}>{busy ? 'Checking…' : 'Connect HubSpot'}</button>
      </div>
    </div>
  );
}

function Connected({ s, onDone }) {
  const [busy, setBusy] = useState(false);
  const run = async (fn, ok) => {
    setBusy(true);
    try { const r = await fn(); r.data.ok === false ? toast.error(r.data.error) : toast.success(ok); onDone(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Something went wrong'); } finally { setBusy(false); }
  };
  const lr = s.last_run || {};
  return (
    <div className="mt-3 text-sm" data-testid="hubspot-connected">
      <p><strong data-testid="hubspot-deal-count">{s.deals}</strong> deals from HubSpot · last good sync {when(s.last_sync_at)}</p>
      {lr.skipped_no_amount > 0 && <p style={{ color: V.muted }}>{lr.skipped_no_amount} deal(s) have no amount in HubSpot and are not counted.</p>}
      {s.last_error && <p data-testid="hubspot-error" style={{ color: V.coral }}>⚠ {s.last_error}</p>}
      <p className="mt-1" style={{ color: V.muted }}>Refreshes every hour, and rereads the last 30 days each night. HubSpot deals replace CSV deals while connected.</p>
      <div className="mt-3 flex gap-2">
        <button type="button" disabled={busy} onClick={() => run(() => api.post('/api/founder/hubspot/sync'), 'HubSpot synced')} data-testid="hubspot-sync"
          className="rounded-full px-4 py-1.5 disabled:opacity-50" style={{ border: `1px solid ${V.line}` }}>Sync now</button>
        <button type="button" disabled={busy} onClick={() => window.confirm('Disconnect HubSpot? Its deals leave the dashboard and CSV deals return. Nothing changes in HubSpot.') && run(() => api.delete('/api/founder/hubspot'), 'HubSpot disconnected')}
          data-testid="hubspot-disconnect" className="rounded-full px-4 py-1.5 disabled:opacity-50" style={{ border: `1px solid ${V.coral}`, color: V.coral }}>Disconnect</button>
      </div>
    </div>
  );
}

export function HubSpotCard({ isDemo }) {
  const [s, setS] = useState(null);
  const load = () => api.get('/api/founder/hubspot').then((r) => setS(r.data)).catch(() => setS({ connected: false }));
  React.useEffect(() => { load(); }, []);
  return (
    <Card testid="sources-hubspot" className="mb-6">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>HubSpot deals <span className="text-xs" style={{ color: V.muted }}>read-only</span></h2>
      {!s ? <p className="mt-2 text-sm" style={{ color: V.muted }}>Loading…</p>
        : isDemo ? <p className="mt-2 text-sm" data-testid="hubspot-demo-note" style={{ color: V.muted }}>Sample data workspace: connect HubSpot from your own workspace.</p>
          : s.connected ? <Connected s={s} onDone={load} /> : <Connect onDone={load} />}
    </Card>
  );
}
