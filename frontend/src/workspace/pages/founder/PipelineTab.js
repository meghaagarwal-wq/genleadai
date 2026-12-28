import React from 'react';
import { Card, NumberButton, StatusNote, Title, V, Loading, ErrorBox, useFounder } from './ui';

const STAGE = { leads: 'Leads', qualified: 'Qualified', proposal: 'Proposal sent', won: 'Won', orders: 'Orders' };

function Insights({ items }) {
  if (!items?.length) return null;
  return (
    <ul className="mb-3" data-testid="pipeline-insights">{items.map((x) => (
      <li key={x.title} className="py-2" style={{ borderTop: `1px solid ${V.line}` }}>
        <p className="font-medium">{x.title}</p><p className="text-sm" style={{ color: V.muted }}>{x.detail}</p>
      </li>))}</ul>
  );
}

function Funnel({ steps, tracked, note, title }) {
  const top = steps[0]?.count || 1;
  return (
    <Card testid="pipeline-funnel">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>{title || 'From lead to customer, this month'}</h2>
      {note && <p className="text-sm" style={{ color: V.muted }}>{note}</p>}
      {tracked === false && <p className="text-sm" style={{ color: V.muted }}>Stage changes are not tracked yet. Import deal stage history to fill this in.</p>}
      <div className="mt-3 space-y-2">{steps.map((s) => (
        <div key={s.stage} data-testid={`funnel-${s.stage}`}>
          <div className="flex justify-between text-sm"><span>{s.label || STAGE[s.stage] || s.stage}</span><strong>{s.count == null ? 'not tracked' : s.count.toLocaleString('en-IN')}{s.repeat ? <span className="ml-1 font-normal text-xs" style={{ color: V.muted }}>({s.new.toLocaleString('en-IN')} new, {s.repeat} repeat)</span> : null}</strong></div>
          <div className="h-2 rounded-full" style={{ background: V.line }}>
            <div className="h-2 rounded-full" style={{ width: `${s.count == null ? 0 : Math.max(2, (s.count / top) * 100)}%`, background: V.primary }} /></div>
        </div>))}</div>
    </Card>
  );
}

function B2B({ data, openRecords }) {
  return (
    <>
      <Card testid="pipeline-deals" className="mb-6">
        <div className="flex flex-wrap gap-6 text-sm" style={{ color: V.muted }}>
          <span>Open in total <NumberButton display={data.open_pipeline.display} testid="pipeline-open"
            onOpen={() => openRecords({ ref: 'open_pipeline', title: 'Open deals' })} /></span>
          <span>Likely <NumberButton display={data.likely_value.display} testid="pipeline-likely"
            onOpen={() => openRecords({ ref: 'likely_value', title: 'Likely value of open deals' })} /></span>
        </div>
        <StatusNote m={data.likely_value} testid="pipeline-likely-status" />
        <p className="mt-1 text-xs" style={{ color: V.muted }}>Likely value is each deal's size multiplied by its chance of closing.</p>
        <div className="mt-4 overflow-x-auto"><table className="w-full text-sm">
          <thead><tr style={{ color: V.muted }}>{['Deal', 'Stage', 'Value', 'Chance', 'Likely value', 'Expected', 'Next step'].map((h) => <th key={h} className="py-2 pr-4 text-left font-medium">{h}</th>)}</tr></thead>
          <tbody>{data.deals.map((d) => (
            <tr key={d.id} data-testid={`deal-row-${d.id}`} style={{ borderTop: `1px solid ${V.line}` }}>
              <td className="py-3 pr-4 font-medium">{d.name}</td><td className="py-3 pr-4">{d.stage}</td>
              <td className="py-3 pr-4">{d.value.display}</td>
              <td className="py-3 pr-4">{d.probability_given ? `${Math.round(d.probability * 100)}%` : 'not given'}</td>
              <td className="py-3 pr-4 font-semibold">{d.likely.display}</td><td className="py-3 pr-4">{d.expected || '—'}</td>
              <td className="py-3 pr-4" style={{ color: d.next_step ? V.ink : V.coral }}>{d.next_step || '⚑ none'}</td>
            </tr>))}</tbody>
        </table></div>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Funnel steps={data.funnel} tracked={data.funnel_tracked} />
        <Card testid="pipeline-stuck">
          <h2 className="text-lg" style={{ fontFamily: V.display }}>Where it gets stuck</h2>
          <Insights items={data.insights} />
          {data.stuck.length === 0 && <p className="text-sm" style={{ color: V.muted }}>No stuck deals.</p>}
          <ul>{data.stuck.map((s) => (
            <li key={s.id} className="py-3" style={{ borderTop: `1px solid ${V.line}` }} data-testid={`stuck-${s.id}`}>
              <p className="font-medium">{s.name} <span className="font-normal" style={{ color: V.muted }}>{s.value.display}</span></p>
              <p className="text-sm" style={{ color: V.coral }}>⚑ {s.reasons.join(' · ')}</p>
              <p className="text-xs" style={{ color: V.muted }}>Activity: {s.activity}</p>
            </li>))}</ul>
          {data.qualify_rate.length > 0 && <div className="mt-3 text-sm" data-testid="pipeline-qualify">
            {data.qualify_rate.filter((q) => q.leads > 0).map((q) => (
              <p key={q.channel} style={{ color: V.muted }}>{q.label}: {q.tracked ? `${Math.round((q.qualified / q.leads) * 100)}% of leads qualify` : 'qualification not tracked'}</p>))}
          </div>}
        </Card>
      </div>
    </>
  );
}

function B2C({ data, openRecords }) {
  return (
    <>
      <Card testid="pipeline-waiting" className="mb-6">
        <div className="flex flex-wrap gap-6 text-sm" style={{ color: V.muted }}>
          <span>Waiting in total <NumberButton display={data.open_pipeline.display} testid="pipeline-open"
            onOpen={() => openRecords({ ref: 'open_pipeline', title: 'Waiting revenue' })} /></span>
          <span>Likely <NumberButton display={data.likely_value.display} testid="pipeline-likely"
            onOpen={() => openRecords({ ref: 'likely_value', title: 'Likely from waiting revenue' })} /></span>
        </div>
        <StatusNote m={data.likely_value} testid="pipeline-likely-status" />
        <p className="mt-1 text-xs" style={{ color: V.muted }}>Likely value is what is waiting, multiplied by how often it usually comes in.</p>
        {data.waiting.length > 0 && <div className="mt-4 overflow-x-auto"><table className="w-full text-sm">
          <thead><tr style={{ color: V.muted }}>{['Waiting revenue', 'Type', 'Value', 'Chance', 'Likely value', 'Expected'].map((h) => <th key={h} className="py-2 pr-4 text-left font-medium">{h}</th>)}</tr></thead>
          <tbody>{data.waiting.map((d) => (
            <tr key={d.id} data-testid={`waiting-row-${d.id}`} style={{ borderTop: `1px solid ${V.line}` }}>
              <td className="py-3 pr-4 font-medium">{d.name}</td><td className="py-3 pr-4">{d.type}</td><td className="py-3 pr-4">{d.value.display}</td>
              <td className="py-3 pr-4">{d.probability != null ? `${Math.round(d.probability * 100)}%` : 'not given'}</td>
              <td className="py-3 pr-4 font-semibold">{d.likely.display}</td><td className="py-3 pr-4">{d.expected || '—'}</td>
            </tr>))}</tbody></table></div>}
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Funnel steps={data.funnel} note={data.funnel_note} title="From lead to order, this month" />
        <Card testid="pipeline-stuck"><h2 className="text-lg" style={{ fontFamily: V.display }}>Where it gets stuck</h2>
          <Insights items={data.insights} />
          {!data.insights?.length && <p className="text-sm" style={{ color: V.muted }}>Not enough data yet.</p>}</Card>
      </div>
    </>
  );
}

export default function PipelineTab({ view, openRecords, ctx }) {
  const { loading, data, error, reload } = useFounder('pipeline', view);
  if (loading) return <Loading testid="pipeline-loading" />;
  if (error) return <ErrorBox error={error} onRetry={reload} testid="pipeline-error" />;
  const b2c = (ctx.mode === 'b2c') || view === 'b2c';
  return (
    <div data-testid="pipeline-tab">
      <Title testid="pipeline-title">{data.title}</Title>
      {b2c ? <B2C data={data} openRecords={openRecords} /> : <B2B data={data} openRecords={openRecords} />}
    </div>
  );
}
