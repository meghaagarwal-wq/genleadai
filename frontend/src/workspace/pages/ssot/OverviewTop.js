import React from 'react';
import { Sparkles, ArrowRight } from 'lucide-react';
import { T, Card, Takeaway, Num, Spark, Bar, useSsot } from './ui';
import { fmtMoney } from '../../demoData/ssotData';

export function TodaySummary({ actionsValue, actionsCount, onReview, onStuck }) {
  const { M, k, sym, periodWord } = useSsot();
  const short = M.targets.leads - k.funnel[0];
  const b = k.bottleneck;
  return (
    <Card testid="today-summary" style={{ background: T.soft }}>
      <div className="flex items-start gap-3 flex-wrap md:flex-nowrap">
        <div className="w-9 h-9 rounded-xl flex items-center justify-center shrink-0" style={{ background: T.ariaSoft, color: T.aria }}>
          <Sparkles size={16} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="uppercase text-[10px] tracking-[0.16em] mb-1" style={{ color: T.aria, fontWeight: 600 }}>Today's summary · from ARIA</div>
          <p className="text-base md:text-lg leading-snug" style={{ fontFamily: T.serif, color: T.ink }} data-testid="today-summary-text">
            {short > 0 ? `You're ${short} ${M.L.leads} short of ${periodWord}'s target of ${M.targets.leads}` : `You've hit ${periodWord}'s ${M.L.lead} target`}, and{' '}
            {b.count} {M.L.deals} are stuck at {b.name} for {b.avgDays} days on average (target {b.target}).
            {' '}{actionsCount ? `${actionsCount} drafted ${actionsCount === 1 ? 'action is ready that touches' : 'actions are ready that touch'} ${fmtMoney(actionsValue, sym)} of pipeline.` : 'All drafted actions are done.'}
          </p>
          <div className="flex gap-2 mt-3 flex-wrap">
            <button onClick={onReview} data-testid="review-actions-btn" className="text-sm px-4 py-2 rounded-full inline-flex items-center gap-2"
              style={{ background: T.aria, color: '#fff', fontWeight: 600 }}>
              Review {actionsCount} ready {actionsCount === 1 ? 'action' : 'actions'} <ArrowRight size={14} />
            </button>
            <button onClick={onStuck} data-testid="show-stuck-btn" className="text-sm px-4 py-2 rounded-full"
              style={{ background: T.card, color: T.ink, border: `1px solid ${T.line}`, fontWeight: 600 }}>
              Show where it's stuck
            </button>
          </div>
        </div>
      </div>
    </Card>
  );
}

function StatCard({ label, value, target, pct, behind, trend, note, onClick, testid }) {
  const color = behind ? T.warn : T.ink;
  return (
    <Card testid={testid} style={behind ? { borderColor: 'rgba(180,83,9,0.35)' } : undefined}>
      <div className="flex items-start justify-between gap-2">
        <div className="text-[11px] uppercase tracking-[0.14em]" style={{ color: T.muted, fontWeight: 600 }}>{label}</div>
        <Spark values={trend} color={behind ? T.warn : T.muted} />
      </div>
      <div className="text-[28px] leading-tight mt-1" style={{ fontFamily: T.serif, color, fontWeight: 600 }}>
        <Num onClick={onClick} testid={`${testid}-value`}>{value}</Num>
      </div>
      <div className="mt-3"><Bar pct={pct} color={behind ? T.warn : T.win} /></div>
      <div className="flex justify-between text-[11px] mt-1.5" style={{ color: T.muted }}>
        <span>{target}</span><span style={{ color: behind ? T.warn : T.win, fontWeight: 600 }}>{behind ? 'Behind target' : 'On track'}</span>
      </div>
      <div className="text-xs mt-2" style={{ color: T.muted }}>{note}</div>
    </Card>
  );
}

export function NumberCards() {
  const { M, k, sym, history, openRecords, leads, periodWord } = useSsot();
  const P = { funnel: k.funnel };
  const t = M.targets;
  const L = M.L;
  const behindCount = [P.funnel[0] < t.leads, k.pipeline < t.pipeline, k.won.length < t.won, k.days > t.days].filter(Boolean).length;
  return (
    <section data-testid="number-cards">
      <Takeaway label={`${periodWord.charAt(0).toUpperCase()}${periodWord.slice(1)} in numbers`}
        text={behindCount === 0 ? 'Everything is on target this month.' : `${behindCount} of 4 numbers are behind target — speed is the biggest gap.`} />
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard testid="card-leads" label={`New ${L.leads}`} value={P.funnel[0]} target={`Target ${t.leads}`}
          pct={(P.funnel[0] / t.leads) * 100} behind={P.funnel[0] < t.leads} trend={history.leads}
          note={`${Math.max(0, t.leads - P.funnel[0])} short of target${history.leads[5] >= Math.max(...history.leads.slice(0, 5)) ? ', but the best month of the last six' : ''}.`}
          onClick={() => openRecords(`New ${L.leads}`, 'leads', leads)} />
        <StatCard testid="card-pipeline" label={L.pipeline} value={<>{fmtMoney(k.pipeline, sym)} <span className="text-sm" style={{ color: T.muted }}>({k.open.length} {L.deals})</span></>}
          target={`Target ${fmtMoney(t.pipeline, sym)}`} pct={(k.pipeline / t.pipeline) * 100} behind={k.pipeline < t.pipeline} trend={history.pipeline}
          note={`Enough to hit target — if the ${k.bottleneck.name} ${L.deals} start moving.`}
          onClick={() => openRecords(L.pipeline, 'deals', k.open)} />
        <StatCard testid="card-won" label={`${L.Deals} ${L.won}`} value={<>{k.won.length} · {fmtMoney(k.wonValue, sym)}</>}
          target={`Target ${t.won}`} pct={(k.won.length / t.won) * 100} behind={k.won.length < t.won} trend={history.won}
          note={k.won.length >= t.won ? 'Target reached.' : `${t.won - k.won.length} more needed to hit target.`}
          onClick={() => openRecords(`${L.Deals} ${L.won} ${periodWord}`, 'deals', k.won)} />
        <StatCard testid="card-days" label={L.daysToClose} value={k.days} target={`Target ${t.days} days`}
          pct={(t.days / k.days) * 100} behind={k.days > t.days} trend={history.days}
          note={`${Math.max(0, k.days - t.days)} days slower than target — mostly time waiting in ${k.bottleneck.name}.`}
          onClick={() => openRecords(`${L.Deals} ${L.won} · time to close`, 'deals', k.won)} />
      </div>
    </section>
  );
}

export function LeadFunnel() {
  const { M, k, leads, openRecords } = useSsot();
  const P = { funnel: k.funnel };
  const max = P.funnel[0];
  const w = k.worstIdx;
  return (
    <Card testid="lead-funnel">
      <Takeaway label={`${M.L.Leads} funnel`}
        text={`Most ${M.L.leads} drop between ${M.funnelStages[w]} and ${M.funnelStages[w + 1]} — only ${k.conv[w]}% move on.`} />
      <div className="space-y-1.5">
        {M.funnelStages.map((s, i) => (
          <div key={s}>
            {i > 0 && (
              <div className="text-[11px] pl-1 py-0.5" style={{ color: i - 1 === w ? T.bad : T.muted, fontWeight: i - 1 === w ? 700 : 500 }}
                data-testid={`funnel-conv-${i}`}>
                ↓ {k.conv[i - 1]}% moved on{i - 1 === w ? ' · worst step' : ''}
              </div>
            )}
            <button className="w-full flex items-center gap-3 text-left" data-testid={`funnel-stage-${i}`}
              onClick={() => (i === 6 ? openRecords(`${M.L.Deals} ${M.L.won}`, 'deals', k.won) : openRecords(`${M.L.Leads} that reached ${s}`, 'leads', leads.filter((l) => l.stage >= i)))}>
              <span className="w-24 shrink-0 text-xs" style={{ color: T.ink, fontWeight: 600 }}>{s}</span>
              <span className="flex-1 h-6 rounded-md relative overflow-hidden" style={{ background: T.soft }}>
                <span className="absolute inset-y-0 left-0 rounded-md ssot-grow"
                  style={{ width: `${(P.funnel[i] / max) * 100}%`, background: i === w + 1 ? T.bad : i === 6 ? T.win : '#A8A29E' }} />
              </span>
              <span className="w-10 text-right text-sm tabular-nums" style={{ color: T.ink, fontWeight: 600 }}>{P.funnel[i]}</span>
            </button>
          </div>
        ))}
      </div>
    </Card>
  );
}

export function LeadSources() {
  const { M, P, k, leads, openRecords } = useSsot();
  const rows = M.sources.map((s, i) => ({ s, i, n: P.sources[i], won: k.wonBySource[i].length }));
  const best = [...rows].sort((a, b) => b.won / b.n - a.won / a.n)[0];
  const max = Math.max(...rows.map((r) => r.n));
  return (
    <Card testid="lead-sources">
      <Takeaway label={`${M.L.Leads} by source`}
        text={`${best.s} convert best: ${best.won} of ${k.won.length} ${M.L.won === 'won' ? 'wins' : 'sales'} from just ${best.n} ${M.L.leads}.`} />
      <div className="space-y-3">
        {rows.map((r) => (
          <button key={r.s} className="w-full text-left" data-testid={`source-${r.i}`}
            onClick={() => openRecords(`${M.L.Leads} from ${r.s}`, 'leads', leads.filter((l) => l.sourceIdx === r.i))}>
            <div className="flex justify-between text-xs mb-1">
              <span style={{ color: T.ink, fontWeight: 600 }}>{r.s}</span>
              <span className="tabular-nums" style={{ color: T.muted }}>
                <span style={{ color: T.ink, fontWeight: 600 }}>{r.n}</span> {M.L.leads}
                {r.won > 0 && <span style={{ color: T.win, fontWeight: 600 }}> · {r.won} {M.L.won}</span>}
              </span>
            </div>
            <div className="h-3 rounded-full relative overflow-hidden" style={{ background: T.soft }}>
              <span className="absolute inset-y-0 left-0 rounded-full ssot-grow" style={{ width: `${(r.n / max) * 100}%`, background: '#A8A29E' }} />
              <span className="absolute inset-y-0 left-0 rounded-full ssot-grow" style={{ width: r.won ? `${Math.max(2, (r.won / max) * 100)}%` : 0, background: T.win }} />
            </div>
          </button>
        ))}
      </div>
    </Card>
  );
}

export function MonthlyTrend() {
  const { M, history, labels, leads, openRecords } = useSsot();
  const vals = history.leads;
  const top = Math.max(...vals, M.targets.leads) * 1.08;
  const cur = vals.length - 1;
  const best = Math.max(...vals.slice(0, cur));
  return (
    <Card testid="monthly-trend">
      <Takeaway label={`${M.L.Leads} per month`}
        text={`${vals[cur]} ${M.L.leads} in ${labels[cur]} — ${vals[cur] > best ? 'the best of the last 6 months' : 'below the recent best'}, ${M.targets.leads - vals[cur] > 0 ? `${M.targets.leads - vals[cur]} short of ${M.targets.leads}` : 'on target'}.`} />
      <div className="relative h-40 flex items-end gap-2 sm:gap-3 mt-8">
        <div className="absolute left-0 right-0 border-t border-dashed z-10" style={{ bottom: `${(M.targets.leads / top) * 100}%`, borderColor: T.warn }}>
          <span className="absolute left-0 -top-4 text-[10px] px-1" style={{ color: T.warn, fontWeight: 600, background: T.card }}>Target {M.targets.leads}</span>
        </div>
        {vals.map((v, i) => (
          <div key={i} className="flex-1 h-full flex items-end">
            <div className="w-full rounded-t-md relative ssot-rise" style={{ height: `${(v / top) * 100}%`, background: i === cur ? T.ink : '#D6D3D1' }}>
              <span className="absolute left-0 right-0 text-center" style={{ top: 6 }}>
                {i === cur ? (
                  <Num testid="monthly-current-value" className="text-xs font-semibold" style={{ color: '#fff' }}
                    onClick={() => openRecords(`${M.L.Leads} in ${labels[i]}`, 'leads', leads)}>{v}</Num>
                ) : <span className="text-xs tabular-nums" style={{ color: T.ink }}>{v}</span>}
              </span>
            </div>
          </div>
        ))}
      </div>
      <div className="flex gap-2 sm:gap-3 mt-1.5">
        {labels.map((l, i) => (
          <span key={i} className="flex-1 text-center text-[11px]" style={{ color: i === cur ? T.ink : T.muted, fontWeight: i === cur ? 700 : 500 }}>{l}</span>
        ))}
      </div>
    </Card>
  );
}
