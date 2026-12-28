import React from 'react';
import { Link } from 'react-router-dom';
import { Card, NumberButton, StatusNote, Title, V, Loading, ErrorBox, useFounder } from './ui';
import { DecisionList } from './Decisions';
import { RevenueChart } from './RevenueChart';
import { WarningList } from './Warnings';

function KeyNumber({ label, m, sub, to, onOpen, testid }) {
  return (
    <Card testid={testid}>
      <p className="text-xs uppercase tracking-wide" style={{ color: V.muted }}>{label}</p>
      <div className="mt-2"><NumberButton big display={m.display} testid={`${testid}-value`} onOpen={onOpen} /></div>
      {sub && <p className="mt-1 text-sm" style={{ color: V.muted }}>{sub}</p>}
      <StatusNote m={m} testid={`${testid}-status`} />
      {to && <Link to={to} data-testid={`${testid}-link`} className="mt-3 inline-block text-sm underline" style={{ color: V.primary }}>Open</Link>}
    </Card>
  );
}

export default function TodayTab({ view, openRecords, ctx, onCount }) {
  const { loading, data, error, reload } = useFounder('today', view);
  React.useEffect(() => { if (data && onCount) onCount(data.decisions.length); }, [data, onCount]);
  if (loading) return <Loading testid="today-loading" />;
  if (error) return <ErrorBox error={error} onRetry={reload} testid="today-error" />;
  const k = data.key_numbers;
  return (
    <div data-testid="today-tab">
      <Title testid="today-title" sub={data.headline.sub}>{data.headline.title}</Title>
      <WarningList warnings={data.warnings} view={view} />
      <Card testid="today-chart" className="mb-6">
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1 text-sm" style={{ color: V.muted }}>
          <span>Booked so far <NumberButton display={data.revenue.display} testid="today-revenue"
            onOpen={() => openRecords({ ref: 'revenue', title: 'Revenue so far' })} /></span>
          <span>Forecast <strong style={{ color: V.ink }} data-testid="today-forecast">{data.forecast.display || '—'}</strong></span>
          <span>Target <strong style={{ color: V.ink }} data-testid="today-target">{data.target?.display || 'not set'}</strong></span>
        </div>
        <StatusNote m={data.forecast} testid="today-forecast-status" />
        <RevenueChart points={data.chart} target={data.target?.minor} forecast={data.forecast.value} />
        {data.flags?.length > 0 && <p data-testid="today-flags" className="mt-2 text-sm" style={{ color: V.coral }}>
          ⚑ {data.flags.map((f) => `${f.deal}: ${f.flag}`).join(' · ')}</p>}
      </Card>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-8">
        <KeyNumber label="Marketing return" m={k.marketing_return} sub={data.spend.display ? `${data.spend.display} spent this month` : null} to="/app/founder/channels" testid="key-marketing-return"
          onOpen={() => openRecords({ ref: 'revenue', title: 'Revenue behind marketing return' })} />
        <KeyNumber label={view === 'b2c' ? 'Likely from waiting revenue' : 'Likely from open deals'} m={k.likely_value} sub={data.open_pipeline.display ? `${data.open_pipeline.display} open in total` : null} to="/app/founder/pipeline" testid="key-likely"
          onOpen={() => openRecords({ ref: 'likely_value', title: 'Likely value of open deals' })} />
        {k.cash_runway.visible && <KeyNumber label="Cash and runway" m={k.cash_runway} testid="key-cash" />}
        <KeyNumber label="Delivery at risk" m={k.delivery} testid="key-delivery" />
      </div>
      <DecisionList decisions={data.decisions} isDemo={ctx.is_demo} canAct={ctx.can_edit} onChanged={reload} />
    </div>
  );
}
