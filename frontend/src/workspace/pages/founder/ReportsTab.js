import React, { useEffect, useState } from 'react';
import { toast } from 'sonner';
import api from '../../../config/api';
import { Card, Title, V, Loading, ErrorBox, useFounder } from './ui';

const AUD = { founder: 'Founder', investor: 'Investor', team_lead: 'Team lead' };
const WHAT = {
  founder: 'Every figure, early warnings and what is waiting on you.',
  investor: 'Headline figures only. No deal or contact names.',
  team_lead: 'Figures, channels and early warnings. No decisions.',
};
const STATUS = { active: 'Receiving', pending_confirmation: 'Waiting for them to confirm', unsubscribed: 'Unsubscribed' };
const field = { background: V.bg, border: `1px solid ${V.line}`, color: V.ink };

function Pick({ value, onChange, options, label, testid }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} aria-label={label} data-testid={testid} className="rounded px-2 py-1.5 text-sm" style={field}>
      {Object.entries(options).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
    </select>
  );
}

function AddRecipient({ onDone, disabled }) {
  const [f, setF] = useState({ email: '', name: '', audience: 'investor', frequency: 'monthly' });
  const add = async () => {
    try {
      const r = await api.post('/api/founder/reports/recipients', f);
      toast.success(r.data.recipient.status === 'active' ? 'Added. You will get the next report.' : 'Added. They get an email to confirm before any report is sent.');
      setF({ ...f, email: '', name: '' }); onDone();
    } catch (e) { toast.error(e.response?.data?.detail?.[0]?.msg || e.response?.data?.detail || 'Could not add'); }
  };
  return (
    <div className="mt-4 flex flex-wrap gap-2">
      <input value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} placeholder="email@company.com" aria-label="Email" data-testid="report-add-email" className="min-w-[200px] flex-1 rounded px-3 py-1.5 text-sm" style={field} />
      <input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Name (optional)" aria-label="Name" data-testid="report-add-name" className="w-40 rounded px-3 py-1.5 text-sm" style={field} />
      <Pick value={f.audience} onChange={(audience) => setF({ ...f, audience })} options={AUD} label="Report type" testid="report-add-audience" />
      <Pick value={f.frequency} onChange={(frequency) => setF({ ...f, frequency })} options={{ weekly: 'Weekly', monthly: 'Monthly' }} label="How often" testid="report-add-frequency" />
      <button type="button" onClick={add} disabled={disabled || !f.email} data-testid="report-add-submit" className="rounded-full px-4 py-1.5 text-sm font-medium disabled:opacity-50" style={{ background: V.primary, color: 'var(--theme-bg)' }}>Add</button>
    </div>
  );
}

function Recipients({ list, onDone, isDemo }) {
  const patch = (r, body) => api.patch(`/api/founder/reports/recipients/${r.id}`, body).then(onDone).catch((e) => toast.error(e.response?.data?.detail || 'Could not save'));
  const remove = (r) => window.confirm(`Stop sending reports to ${r.email}?`) && api.delete(`/api/founder/reports/recipients/${r.id}`).then(onDone);
  return (
    <Card testid="reports-recipients" className="mb-6">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>Who gets a report</h2>
      {isDemo && <p className="mt-1 text-sm" data-testid="reports-demo-note" style={{ color: V.muted }}>Sample data workspace: you can preview reports, but nothing is sent.</p>}
      {list.length === 0 ? <p className="mt-2 text-sm" style={{ color: V.muted }}>Nobody yet. Add yourself, an investor or a team lead.</p> : (
        <ul className="mt-2">{list.map((r) => (
          <li key={r.id} data-testid={`recipient-${r.id}`} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm" style={{ borderTop: `1px solid ${V.line}` }}>
            <div><p className="font-medium">{r.name ? `${r.name} · ` : ''}{r.email}</p>
              <p style={{ color: r.status === 'active' ? V.muted : V.coral }} data-testid={`recipient-${r.id}-status`}>{STATUS[r.status]}</p></div>
            <div className="flex flex-wrap items-center gap-2">
              <Pick value={r.audience} onChange={(audience) => patch(r, { audience })} options={AUD} label="Report type" testid={`recipient-${r.id}-audience`} />
              <Pick value={r.frequency} onChange={(frequency) => patch(r, { frequency })} options={{ weekly: 'Weekly', monthly: 'Monthly' }} label="How often" testid={`recipient-${r.id}-frequency`} />
              {r.audience === 'founder' && <label className="flex items-center gap-1"><input type="checkbox" checked={!!r.alerts} onChange={(e) => patch(r, { alerts: e.target.checked })} data-testid={`recipient-${r.id}-alerts`} /> Early-warning emails</label>}
              <button type="button" onClick={() => remove(r)} data-testid={`recipient-${r.id}-remove`} className="underline" style={{ color: V.muted }}>Remove</button>
            </div>
          </li>))}</ul>)}
      <AddRecipient onDone={onDone} disabled={isDemo} />
    </Card>
  );
}

function Preview({ isDemo }) {
  const [aud, setAud] = useState('founder');
  const [kind, setKind] = useState('weekly');
  const [p, setP] = useState(null);
  useEffect(() => {
    setP(null);
    api.get('/api/founder/reports/preview', { params: { audience: aud, kind } }).then((r) => setP(r.data)).catch((e) => setP({ error: e.response?.data?.detail || e.message }));
  }, [aud, kind]);
  const test = async () => {
    try { const r = await api.post('/api/founder/reports/send-test', { audience: aud, kind }); r.data.delivered ? toast.success(`Test sent to ${r.data.to}`) : toast.error(`Not delivered (${r.data.delivery_status})`); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not send'); }
  };
  return (
    <Card testid="reports-preview" className="mb-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg" style={{ fontFamily: V.display }}>Preview</h2>
        <div className="flex flex-wrap gap-2">
          <Pick value={aud} onChange={setAud} options={AUD} label="Preview report type" testid="preview-audience" />
          <Pick value={kind} onChange={setKind} options={{ weekly: 'Weekly', monthly: 'Monthly' }} label="Preview frequency" testid="preview-kind" />
          <button type="button" onClick={test} disabled={isDemo} data-testid="preview-send-test" className="rounded-full px-4 py-1.5 text-sm disabled:opacity-50" style={{ border: `1px solid ${V.line}` }}>Send a test to me</button>
        </div>
      </div>
      <p className="mt-1 text-sm" style={{ color: V.muted }}>{WHAT[aud]}{p?.snapshot?.scope ? ` Covers: ${p.snapshot.scope}.` : ''}</p>
      {!p ? <div className="mt-4"><Loading testid="preview-loading" /></div> : p.error ? <p className="mt-4" style={{ color: V.coral }}>{p.error}</p> : (
        <>
          <p className="mt-4 text-sm" data-testid="preview-subject"><span style={{ color: V.muted }}>Subject: </span>{p.subject}</p>
          <iframe title="Report preview" srcDoc={p.html} sandbox="" data-testid="preview-frame" className="mt-3 h-[560px] w-full rounded-xl" style={{ background: '#fffdf8', border: `1px solid ${V.line}` }} />
        </>)}
    </Card>
  );
}

export default function ReportsTab({ ctx }) {
  const { loading, data, error, reload } = useFounder('reports');
  if (loading) return <Loading testid="reports-loading" />;
  if (error) return <ErrorBox error={error} onRetry={reload} testid="reports-error" />;
  return (
    <div data-testid="reports-tab">
      <Title testid="reports-title" sub={`Weekly: ${data.schedule.weekly}. Monthly: ${data.schedule.monthly}. Times are ${data.schedule.timezone}. Each report is built once from the dashboard's own figures and saved.`}>
        {data.recipients.filter((r) => r.status === 'active').length} people get your reports</Title>
      <Recipients list={data.recipients} onDone={reload} isDemo={ctx.is_demo} />
      <Preview isDemo={ctx.is_demo} />
      <Card testid="reports-history">
        <h2 className="text-lg" style={{ fontFamily: V.display }}>Sent</h2>
        {data.sends.length === 0 ? <p className="mt-2 text-sm" style={{ color: V.muted }}>No reports sent yet.</p> : (
          <ul className="mt-2 text-sm">{data.sends.map((s) => (
            <li key={`${s.email}-${s.period_key}`} className="py-2" style={{ borderTop: `1px solid ${V.line}` }}>
              {s.period_key} · {s.email} · {AUD[s.audience]} · <span style={{ color: s.status === 'sent' ? V.muted : V.coral }}>{s.status}{s.delivery_status ? ` (${s.delivery_status})` : ''}</span>
            </li>))}</ul>)}
      </Card>
    </div>
  );
}
