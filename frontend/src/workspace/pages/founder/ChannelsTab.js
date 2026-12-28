import React, { useEffect, useState } from 'react';
import api from '../../../config/api';
import { Card, NumberButton, StatusNote, Title, V, Loading, ErrorBox, useFounder } from './ui';

function ChannelTable({ rows, period, openRecords }) {
  const open = (c, what) => openRecords({ ref: `channel:${c.channel}:${what}`, period, title: `${c.label}: ${what}` });
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" data-testid={`channels-table-${period}`}>
        <thead><tr style={{ color: V.muted }}>
          {['Channel', 'Spend', 'Revenue', 'Leads', 'Customers', 'Cost per customer', 'Return'].map((h) => <th key={h} className="py-2 pr-4 text-left font-medium">{h}</th>)}
        </tr></thead>
        <tbody>{rows.map((c) => {
          const losing = c.return != null && c.return < 1;
          return (
            <tr key={c.channel} data-testid={`channel-row-${c.channel}`} style={{ borderTop: `1px solid ${V.line}` }}>
              <td className="py-3 pr-4 font-medium">{c.label}</td>
              <td className="py-3 pr-4">{c.spend ? <NumberButton display={c.spend.display} testid={`channel-${c.channel}-spend`} onOpen={() => open(c, 'spend')} /> : <span style={{ color: V.muted }}>no spend</span>}</td>
              <td className="py-3 pr-4"><NumberButton display={c.revenue.display} testid={`channel-${c.channel}-revenue`} onOpen={() => open(c, 'revenue')} /></td>
              <td className="py-3 pr-4"><NumberButton display={String(c.leads)} testid={`channel-${c.channel}-leads`} onOpen={() => open(c, 'leads')} /></td>
              <td className="py-3 pr-4">{c.customers}</td>
              <td className="py-3 pr-4">{c.cost_per_customer?.display || '—'}</td>
              <td className="py-3 pr-4 font-semibold" style={{ color: losing ? V.coral : V.ink }} data-testid={`channel-${c.channel}-return`}>
                {c.return_display ? <>{losing && <span aria-hidden>▼ </span>}{c.return_display}{losing && <span className="sr-only"> (earns less than it costs)</span>}</> : '—'}
              </td>
            </tr>
          );
        })}</tbody>
      </table>
    </div>
  );
}

function BudgetSlider({ rows, view, assumption }) {
  const sources = rows.filter((c) => c.spend?.minor > 0);
  const targets = rows.filter((c) => c.scalable && c.return != null);
  const [from, setFrom] = useState(sources[0]?.channel || '');
  const [to, setTo] = useState(targets.find((c) => c.channel !== sources[0]?.channel)?.channel || '');
  const max = sources.find((c) => c.channel === from)?.spend?.minor || 0;
  const [pct, setPct] = useState(50);
  const [est, setEst] = useState(null);
  const amount = Math.round((max * pct) / 100);
  useEffect(() => {
    if (!from || !to || from === to || amount <= 0) { setEst(null); return; }
    api.get('/api/founder/channels/simulate', { params: { from_channel: from, to_channel: to, amount_minor: amount, view } })
      .then((r) => setEst(r.data)).catch((e) => setEst({ error: e.response?.data?.detail }));
  }, [from, to, amount, view]);
  if (sources.length < 1 || targets.length < 2) return null;
  const sel = { background: V.bg, border: `1px solid ${V.line}`, color: V.ink };
  return (
    <Card testid="budget-slider" className="mt-6">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>Try moving budget <span className="ml-2 rounded-full px-2 py-0.5 text-xs" style={{ border: `1px solid ${V.line}`, color: V.muted }}>Estimated</span></h2>
      <div className="mt-3 flex flex-wrap gap-3 text-sm">
        <label>From <select value={from} onChange={(e) => setFrom(e.target.value)} data-testid="budget-from" className="ml-1 rounded px-2 py-1" style={sel}>
          {sources.map((c) => <option key={c.channel} value={c.channel}>{c.label}</option>)}</select></label>
        <label>To <select value={to} onChange={(e) => setTo(e.target.value)} data-testid="budget-to" className="ml-1 rounded px-2 py-1" style={sel}>
          {targets.filter((c) => c.channel !== from).map((c) => <option key={c.channel} value={c.channel}>{c.label}</option>)}</select></label>
      </div>
      <input type="range" min="5" max="100" step="5" value={pct} onChange={(e) => setPct(Number(e.target.value))}
        data-testid="budget-amount" aria-label="Share of spend to move" className="mt-4 w-full" style={{ accentColor: 'var(--theme-primary)' }} />
      <p className="text-sm" style={{ color: V.muted }}>{pct}% of its spend</p>
      <p className="mt-2 text-2xl" data-testid="budget-estimate" style={{ fontFamily: V.display }}>
        {est?.error || (est ? `${est.estimated_change.minor >= 0 ? '+' : ''}${est.estimated_change.display}` : '—')}</p>
      <p className="text-xs" style={{ color: V.muted }}>{assumption} It never changes a real budget.</p>
    </Card>
  );
}

export default function ChannelsTab({ view, openRecords }) {
  const { loading, data, error, reload } = useFounder('channels', view);
  const [period, setPeriod] = useState('month');
  const [whatIf, setWhatIf] = useState(null);
  if (loading) return <Loading testid="channels-loading" />;
  if (error) return <ErrorBox error={error} onRetry={reload} testid="channels-error" />;
  const rows = period === 'month' ? data.month : data.last_90;
  return (
    <div data-testid="channels-tab">
      <Title testid="channels-title" sub={`Return for each ${data.revenue.currency} spent: ${data.marketing_return.display || '—'} across paid channels this month.`}>{whatIf ? whatIf.title : data.title}</Title>
      <Card>
        <div className="mb-3 flex gap-2" role="tablist">
          {[['month', 'This month'], ['90d', 'Last 90 days']].map(([k, l]) => (
            <button key={k} type="button" role="tab" aria-selected={period === k} onClick={() => setPeriod(k)} data-testid={`channels-period-${k}`}
              className="rounded-full px-3 py-1 text-sm" style={{ border: `1px solid ${period === k ? V.primary : V.line}`, color: period === k ? V.primary : V.muted }}>{l}</button>
          ))}
        </div>
        <ChannelTable rows={whatIf?.rows || rows} period={period} openRecords={whatIf ? () => {} : openRecords} />
        {(whatIf ? whatIf.sentence : period === 'month' ? data.sentence : data.sentence_90) && <p className="mt-3 text-sm" data-testid="channels-sentence">{whatIf ? whatIf.sentence : period === 'month' ? data.sentence : data.sentence_90}</p>}
        {!whatIf && period === 'month' && <p className="mt-1 text-sm" data-testid="channels-total"><strong>{data.total.display} in total</strong>, the same revenue as the Today tab.</p>}
        <p data-testid="channels-adds-up" className="mt-3 text-xs" style={{ color: V.muted }}>
          {data.adds_up ? '✓ Channels, existing customers and Unknown add up to total revenue.' : '⚠ Channel revenue does not add up to the total.'}</p>
        <StatusNote m={data.marketing_return} testid="channels-return-status" />
      </Card>
      {!whatIf && <BudgetSlider rows={data.month} view={view} assumption={data.assumption} />}
      <WhatIf onResult={setWhatIf} active={!!whatIf} />
    </div>
  );
}

function WhatIf({ onResult, active }) {
  const [text, setText] = useState('');
  const [errors, setErrors] = useState([]);
  const run = async () => {
    try {
      const r = await api.post('/api/founder/channels/whatif', { text });
      setErrors(r.data.errors);
      onResult(r.data.rows.length ? r.data : null);
    } catch (e) { setErrors([{ line: '-', error: e.response?.data?.detail || 'Could not read that' }]); }
  };
  return (
    <Card testid="whatif" className="mt-6">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>Try it with your own channel figures <span className="ml-2 rounded-full px-2 py-0.5 text-xs" style={{ border: `1px solid ${V.line}`, color: V.muted }}>What-if, not saved</span></h2>
      <p className="text-sm" style={{ color: V.muted }}>One channel per line: name, spend, leads, customers, revenue. It replaces this month's channels on this page until you clear it.</p>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={4} data-testid="whatif-input" aria-label="Channel figures"
        placeholder={'LinkedIn outreach, 110000, 42, 3, 1260000\nMeta Ads, 180000, 74, 1, 120000'}
        className="mt-3 w-full rounded-lg px-3 py-2 text-sm" style={{ background: V.bg, border: `1px solid ${V.line}`, color: V.ink }} />
      {errors.length > 0 && <ul className="text-xs" style={{ color: V.coral }} data-testid="whatif-errors">{errors.map((e) => <li key={e.line}>Line {e.line}: {e.error}</li>)}</ul>}
      <div className="mt-2 flex gap-2">
        <button type="button" onClick={run} disabled={!text.trim()} data-testid="whatif-run" className="rounded-full px-4 py-1.5 text-sm font-medium disabled:opacity-50" style={{ background: V.primary, color: 'var(--theme-bg)' }}>Show my figures</button>
        {active && <button type="button" onClick={() => { onResult(null); setText(''); setErrors([]); }} data-testid="whatif-clear" className="rounded-full px-4 py-1.5 text-sm" style={{ border: `1px solid ${V.line}` }}>Back to real figures</button>}
      </div>
    </Card>
  );
}
