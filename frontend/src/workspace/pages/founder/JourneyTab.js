import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import api from '../../../config/api';
import JourneyFlowchart from '../JourneyFlowchart';
import { Card, Title, V, Loading, ErrorBox, useFounder } from './ui';

const CH = { email: 'Email', whatsapp: 'WhatsApp', linkedin_nudge: 'LinkedIn task', call_reminder: 'SDR call task' };

function AccountCard({ a, stages, canEdit, onMove, onStart }) {
  return (
    <li data-testid={`journey-account-${a.key.replace(/[^a-z0-9]/gi, '-')}`} className="rounded-xl p-3"
      style={{ background: V.card, border: `1px solid ${a.needs_review ? V.coral : V.line}` }}>
      <p className="font-medium">{a.name}</p>
      <p className="text-xs" style={{ color: V.muted }}>{a.contacts} contact{a.contacts > 1 ? 's' : ''}{a.deal_value ? ` · ${a.deal_value.display}` : ''}</p>
      {a.next_step
        ? <p className="mt-1 text-sm">Next: {CH[a.next_step.channel] || a.next_step.channel} · step {a.next_step.step}{a.next_step.due ? ` · due ${String(a.next_step.due).slice(0, 10)}` : ''}</p>
        : <p className="mt-1 text-sm" style={{ color: V.muted }}>No step waiting</p>}
      {a.awaiting_approval > 0 && <p className="text-xs" style={{ color: V.primary }}>{a.awaiting_approval} message(s) waiting for your approval</p>}
      {a.needs_review && <p className="text-xs" style={{ color: V.coral }}>⚑ A colleague said no. Review before resuming.</p>}
      {canEdit && (
        <div className="mt-2 flex flex-wrap gap-2">
          <select value={a.stage} onChange={(e) => onMove(a, e.target.value)} aria-label={`Move ${a.name}`} data-testid={`journey-move-${a.key.replace(/[^a-z0-9]/gi, '-')}`}
            className="rounded px-2 py-1 text-xs" style={{ background: V.bg, border: `1px solid ${V.line}`, color: V.ink }}>
            {stages.map((s) => <option key={s}>{s}</option>)}</select>
          {a.stage === 'Not started' && <button type="button" onClick={() => onStart(a)} data-testid={`journey-start-${a.key.replace(/[^a-z0-9]/gi, '-')}`}
            className="rounded-full px-3 py-1 text-xs" style={{ border: `1px solid ${V.primary}`, color: V.primary }}>Start journey</button>}
        </div>
      )}
    </li>
  );
}

function Board({ data, canEdit, reload, view }) {
  const move = async (a, stage) => {
    try { await api.post('/api/founder/journey/stage', { key: a.key, stage }, { params: { view } }); toast.success(`${a.name} moved to ${stage}. CRM not changed.`); reload(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not move'); }
  };
  const start = async (a) => {
    try { const r = await api.post('/api/founder/journey/start', { key: a.key }, { params: { view } }); toast.success(r.data.note); reload(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not start'); }
  };
  return (
    <div className="flex gap-4 overflow-x-auto pb-2" data-testid="journey-board">
      {data.stages.map((s) => {
        const items = data.accounts.filter((a) => a.stage === s);
        return (
          <section key={s} className="w-72 shrink-0" aria-label={s} data-testid={`journey-col-${s.replace(/\s+/g, '-').toLowerCase()}`}>
            <h2 className="mb-2 text-sm font-medium" style={{ color: V.muted }}>{s} · {items.length}</h2>
            <ul className="space-y-2">{items.map((a) => <AccountCard key={a.key} a={a} stages={data.stages} canEdit={canEdit} onMove={move} onStart={start} />)}</ul>
          </section>
        );
      })}
    </div>
  );
}

function Flow() {
  const [tps, setTps] = useState(null);
  useEffect(() => { api.get('/api/journey/touchpoints').then((r) => setTps((r.data.touchpoints || []).sort((a, b) => a.number - b.number))).catch(() => setTps([])); }, []);
  if (!tps) return <Loading testid="journey-flow-loading" />;
  if (!tps.length) return <Card testid="journey-flow-empty"><p className="text-sm" style={{ color: V.muted }}>No journey map yet. <Link to="/app/touchpoints" className="underline">Build it in the journey editor</Link>.</p></Card>;
  const ro = () => toast('Edit steps in the journey editor.');
  return <div data-testid="journey-flowchart"><JourneyFlowchart tps={tps} journeyStrength={null} onScoreWithAI={ro} onPatch={ro} onRegenerate={ro} onReorder={ro} onInsertAfter={ro} /></div>;
}

export default function JourneyTab({ view, ctx }) {
  const { loading, data, error, reload } = useFounder('journey', view);
  const [mode, setMode] = useState('board');
  if (loading) return <Loading testid="journey-loading" />;
  if (error) return <ErrorBox error={error} onRetry={reload} testid="journey-error" />;
  return (
    <div data-testid="journey-tab">
      <Title testid="journey-title" sub={data.note}>{data.title}</Title>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {[['board', 'Pipeline board'], ['flow', 'Flowchart']].map(([k, l]) => (
          <button key={k} type="button" aria-pressed={mode === k} onClick={() => setMode(k)} data-testid={`journey-mode-${k}`}
            className="rounded-full px-3 py-1 text-sm" style={{ border: `1px solid ${mode === k ? V.primary : V.line}`, color: mode === k ? V.primary : V.muted }}>{l}</button>))}
        <Link to="/app/touchpoints" data-testid="journey-edit-link" className="ml-auto text-sm underline" style={{ color: V.primary }}>Edit journey</Link>
      </div>
      <p className="mb-4 text-xs" style={{ color: V.muted }}>Email and WhatsApp steps wait for your approval. WhatsApp needs the person's consent. LinkedIn and calls become tasks for a person. A reply pauses everyone at that company; a "no" stops that person on every channel.</p>
      {mode === 'board' ? (data.accounts.length ? <Board data={data} canEdit={ctx.can_edit} reload={reload} view={view} />
        : <Card testid="journey-empty"><p className="text-sm" style={{ color: V.muted }}>No accounts in a journey yet. Start one from a lead, or build the journey map first.</p></Card>) : <Flow />}
    </div>
  );
}
