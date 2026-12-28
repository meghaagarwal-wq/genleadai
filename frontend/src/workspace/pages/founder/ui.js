import React, { useEffect, useRef, useState } from 'react';
import api from '../../../config/api';

export const V = {
  bg: 'var(--theme-bg)', card: 'var(--theme-surface)', ink: 'var(--theme-text)', muted: 'var(--theme-text-muted)',
  line: 'var(--theme-border)', primary: 'var(--theme-primary)', coral: 'var(--theme-red)',
  display: 'var(--font-display)',
};

const STATUS = {
  ok: null,
  stale: { label: 'Out of date', icon: '◷' },
  mismatch: { label: 'Tools disagree', icon: '≠' },
  partial: { label: 'Partly shown', icon: '◐' },
  not_connected: { label: 'Not connected', icon: '○' },
};
const TRUST = { exact: 'Exact', judged: 'Judged', estimated: 'Estimated' };

export function Card({ children, testid, className = '', style }) {
  return (
    <section data-testid={testid} className={`rounded-2xl p-5 md:p-6 ${className}`}
      style={{ background: V.card, border: `1px solid ${V.line}`, ...style }}>{children}</section>
  );
}

export function Title({ children, sub, testid }) {
  return (
    <header className="mb-6 max-w-3xl">
      <h1 data-testid={testid} className="text-2xl sm:text-3xl lg:text-4xl leading-tight"
        style={{ fontFamily: V.display, color: V.ink }}>{children}</h1>
      {sub && <p className="mt-2 text-sm md:text-base" style={{ color: V.muted }}>{sub}</p>}
    </header>
  );
}

export function StatusNote({ m, testid }) {
  if (!m) return null;
  const s = STATUS[m.status];
  const attention = m.status === 'stale' || m.status === 'mismatch';
  return (
    <div data-testid={testid} className="mt-2 flex flex-wrap items-center gap-2 text-xs" style={{ color: V.muted }}>
      {m.trust && <span className="rounded-full px-2 py-0.5" style={{ border: `1px solid ${V.line}` }}>{TRUST[m.trust]}</span>}
      {s && (
        <span className="rounded-full px-2 py-0.5 font-medium"
          style={{ color: attention ? V.coral : V.muted, border: `1px solid ${attention ? V.coral : V.line}` }}>
          <span aria-hidden>{s.icon}</span> {s.label}
        </span>
      )}
      {m.reason && <span>{m.reason}</span>}
      {(m.separate_currencies || []).map((c) => <span key={c.currency}>+ {c.display} kept separate</span>)}
      {(m.rates_used || []).map((r) => <span key={r.base}>1 {r.base} = {r.rate} {r.quote} (rate of {r.date})</span>)}
    </div>
  );
}

export function NumberButton({ display, onOpen, testid, big }) {
  if (display == null) return <span data-testid={testid} className={big ? 'text-3xl' : ''} style={{ color: V.muted }}>—</span>;
  return (
    <button type="button" data-testid={testid} onClick={onOpen}
      className={`font-semibold underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 rounded ${big ? 'text-3xl' : ''}`}
      style={{ color: V.ink, fontFamily: big ? V.display : undefined }} aria-label={`${display}, show the records behind it`}>
      {display}
    </button>
  );
}

export function Loading({ testid }) {
  return (
    <div data-testid={testid} className="space-y-4" aria-busy="true">
      {[0, 1, 2].map((i) => <div key={i} className="h-24 rounded-2xl animate-pulse" style={{ background: V.line }} />)}
    </div>
  );
}

export function ErrorBox({ error, onRetry, testid }) {
  return (
    <Card testid={testid}>
      <p className="font-medium" style={{ color: V.coral }}>⚠ Could not load this page.</p>
      <p className="mt-1 text-sm" style={{ color: V.muted }}>{error}</p>
      {onRetry && <button type="button" onClick={onRetry} data-testid={`${testid}-retry`}
        className="mt-3 rounded-full px-4 py-1.5 text-sm" style={{ border: `1px solid ${V.line}` }}>Try again</button>}
    </Card>
  );
}

export function useFounder(path, view) {
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const load = () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    api.get(`/api/founder/${path}`, { params: view ? { view } : {} })
      .then((r) => setState({ loading: false, data: r.data, error: null }))
      .catch((e) => setState({ loading: false, data: null, error: e.response?.data?.detail || e.message }));
  };
  useEffect(load, [path, view]); // eslint-disable-line react-hooks/exhaustive-deps
  return { ...state, reload: load };
}

function useDialogKeys(open, onClose, ref) {
  useEffect(() => {
    if (!open) return undefined;
    const before = document.activeElement;
    ref.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') { onClose(); return; }
      if (e.key !== 'Tab' || !ref.current) return;
      const items = ref.current.querySelectorAll('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('keydown', onKey); before?.focus?.(); };
  }, [open, onClose, ref]);
}

export function RecordsDrawer({ open, onClose, view }) {
  const [data, setData] = useState(null);
  const panel = useRef(null);
  useDialogKeys(open, onClose, panel);
  useEffect(() => {
    if (!open) return;
    setData(null);
    api.get('/api/founder/records', { params: { ref: open.ref, view, period: open.period } })
      .then((r) => setData(r.data)).catch((e) => setData({ error: e.response?.data?.detail || e.message }));
  }, [open, view]);
  if (!open) return null;
  const download = async () => {
    const r = await api.get('/api/founder/records', { params: { ref: open.ref, view, period: open.period, format: 'csv' }, responseType: 'blob' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(r.data);
    a.download = `${open.ref.replace(/:/g, '_')}.csv`;
    a.click();
  };
  const cols = data?.rows?.length ? Object.keys(data.rows[0]).filter((c) => c !== 'amount_minor') : [];
  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={open.title}>
      <button type="button" className="absolute inset-0" style={{ background: 'rgba(0,0,0,0.35)' }} onClick={onClose}
        aria-label="Close" data-testid="records-drawer-backdrop" />
      <div ref={panel} tabIndex={-1} data-testid="records-drawer" className="relative h-full w-full max-w-3xl overflow-y-auto p-6 outline-none"
        style={{ background: V.bg, color: V.ink }}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-xl" style={{ fontFamily: V.display }}>{open.title}</h2>
            {data && !data.error && <p data-testid="records-drawer-total" className="text-sm" style={{ color: V.muted }}>
              {data.rows.length} records add up to {data.display}</p>}
          </div>
          <div className="flex gap-2">
            <button type="button" onClick={download} data-testid="records-drawer-csv"
              className="rounded-full px-3 py-1.5 text-sm" style={{ border: `1px solid ${V.line}` }}>Export CSV</button>
            <button type="button" onClick={onClose} data-testid="records-drawer-close"
              className="rounded-full px-3 py-1.5 text-sm" style={{ border: `1px solid ${V.line}` }}>Close</button>
          </div>
        </div>
        {!data && <div className="mt-6"><Loading testid="records-drawer-loading" /></div>}
        {data?.error && <p className="mt-6" style={{ color: V.coral }}>{data.error}</p>}
        {data?.rows && (data.rows.length === 0
          ? <p className="mt-6 text-sm" style={{ color: V.muted }}>No records behind this number.</p>
          : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-sm" data-testid="records-drawer-table">
                <thead><tr>{cols.map((c) => <th key={c} className="py-2 pr-4 text-left font-medium" style={{ color: V.muted }}>{c.replace(/^_/, '').replace(/_/g, ' ')}</th>)}</tr></thead>
                <tbody>{data.rows.map((r, i) => (
                  <tr key={i} style={{ borderTop: `1px solid ${V.line}` }}>
                    {cols.map((c) => <td key={c} className="py-2 pr-4 whitespace-nowrap">{String(r[c] ?? '')}</td>)}
                  </tr>))}</tbody>
              </table>
            </div>
          ))}
      </div>
    </div>
  );
}
