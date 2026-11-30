import React, { useState } from 'react';
import { Plus, AlertTriangle, Sparkles } from 'lucide-react';
import { T, Card, Takeaway, Num, Avatar, Sheet, statusMeta, useSsot } from './ui';
import { fmtMoney } from '../../demoData/ssotData';

export function PipelineBoard({ highlight, boardRef }) {
  const { M, k, sym, openRecords, openDeal, moveDeal, addDeal } = useSsot();
  const [dragId, setDragId] = useState(null);
  const [overCol, setOverCol] = useState(null);
  const [adding, setAdding] = useState(false);
  const b = k.bottleneck;
  return (
    <section ref={boardRef} data-testid="pipeline-board">
      <Takeaway label="CRM pipeline"
        text={`${b.count} ${M.L.deals} are sitting in ${b.name} for ${b.avgDays} days on average — the target is ${b.target}.`}
        right={<button onClick={() => setAdding(true)} data-testid="add-deal-btn" className="text-sm px-3 py-1.5 rounded-full inline-flex items-center gap-1.5"
          style={{ background: T.card, border: `1px solid ${T.line}`, color: T.ink, fontWeight: 600 }}><Plus size={14} /> Add {M.L.deal}</button>} />
      <div className="overflow-x-auto pb-2 -mx-1 px-1">
        <div className="flex gap-3">
          {k.cols.map((c, ci) => {
            const isB = c === b;
            const lit = isB && highlight;
            return (
              <div key={c.name}
                onDragOver={(e) => { e.preventDefault(); setOverCol(ci); }}
                onDragLeave={() => setOverCol(null)}
                onDrop={(e) => { e.preventDefault(); if (dragId) moveDeal(dragId, ci); setDragId(null); setOverCol(null); }}
                className="flex-1 min-w-[200px] rounded-2xl p-3 transition-shadow"
                style={{ background: overCol === ci ? T.ariaSoft : T.soft, border: `1px solid ${isB ? T.bad : T.line}`,
                         boxShadow: lit ? `0 0 0 4px ${T.badSoft}` : 'none' }}
                data-testid={`board-col-${ci}`}>
                <div className="mb-3">
                  <div className="flex items-center justify-between">
                    <span className="text-sm" style={{ color: T.ink, fontWeight: 700 }}>{c.name}</span>
                    <Num testid={`board-col-${ci}-count`} className="text-xs px-2 py-0.5 rounded-full" style={{ background: T.card, border: `1px solid ${T.line}` }}
                      onClick={() => openRecords(`${c.name} · ${M.L.deals}`, 'deals', c.deals)}>{c.count}</Num>
                  </div>
                  <div className="text-xs mt-1 tabular-nums" style={{ color: T.muted }}>
                    <Num testid={`board-col-${ci}-value`} onClick={() => openRecords(`${c.name} · ${M.L.deals}`, 'deals', c.deals)}>{fmtMoney(c.value, sym)}</Num>
                    {ci < 5 && <> · avg {c.avgDays}d <span style={{ color: T.muted }}>(target {c.target}d)</span></>}
                  </div>
                  {isB && (
                    <div className="mt-2 text-[11px] px-2 py-1 rounded-md inline-flex items-center gap-1" style={{ background: T.badSoft, color: T.bad, fontWeight: 700 }}
                      data-testid="bottleneck-flag">
                      <AlertTriangle size={11} /> Bottleneck · {c.avgDays} days vs {c.target} target
                    </div>
                  )}
                </div>
                <div className="space-y-2 min-h-[60px] max-h-[520px] overflow-y-auto pr-0.5">
                  {c.deals.map((d) => <DealCard key={d.id} d={d} onDragStart={() => setDragId(d.id)} onClick={() => openDeal(d)} />)}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      {adding && <AddDealSheet onClose={() => setAdding(false)} onAdd={(d) => { addDeal(d); setAdding(false); }} />}
    </section>
  );
}

function DealCard({ d, onDragStart, onClick }) {
  const { sym } = useSsot();
  const [label, color] = statusMeta(d.status);
  return (
    <div draggable onDragStart={onDragStart} onClick={onClick} data-testid={`deal-${d.id}`}
      className="rounded-xl p-3 cursor-pointer hover:-translate-y-0.5 transition-transform"
      style={{ background: T.card, border: `1px solid ${T.line}` }}>
      <div className="flex items-start justify-between gap-2">
        <div className="text-sm truncate" style={{ color: T.ink, fontWeight: 600 }}>{d.name}</div>
        <span className="w-2.5 h-2.5 rounded-full mt-1 shrink-0" style={{ background: color }} title={label} data-testid={`deal-${d.id}-status`} />
      </div>
      <div className="text-[11px] mt-0.5" style={{ color: T.muted }}>{d.segment}</div>
      <div className="flex items-center justify-between mt-2">
        <span className="text-sm tabular-nums" style={{ color: T.ink, fontWeight: 600 }}>{fmtMoney(d.value, sym)}</span>
        <span className="flex items-center gap-2 text-[11px]" style={{ color: T.muted }}>
          {d.col < 5 ? `${d.daysInStage}d in stage` : `${d.cycleDays}d to close`} <Avatar initials={d.owner.initials} />
        </span>
      </div>
    </div>
  );
}

function AddDealSheet({ onClose, onAdd }) {
  const { M, sym } = useSsot();
  const [name, setName] = useState('');
  const [seg, setSeg] = useState(0);
  const [value, setValue] = useState(M.segDealBase[0]);
  const input = 'w-full text-sm rounded-lg px-3 py-2 outline-none';
  const st = { background: T.card, border: `1px solid ${T.line}`, color: T.ink };
  return (
    <Sheet title={`Add a ${M.L.deal}`} sub="Adds it to New. Sample data only — nothing is saved." onClose={onClose} testid="add-deal-sheet">
      <div className="space-y-4">
        <label className="block text-xs" style={{ color: T.muted }}>{M.L.company} name
          <input className={`${input} mt-1`} style={st} value={name} onChange={(e) => setName(e.target.value)} placeholder={`${M.L.company} Z1`} data-testid="add-deal-name" />
        </label>
        <label className="block text-xs" style={{ color: T.muted }}>Segment
          <select className={`${input} mt-1`} style={st} value={seg} onChange={(e) => { setSeg(Number(e.target.value)); setValue(M.segDealBase[Number(e.target.value)]); }} data-testid="add-deal-segment">
            {M.segments.map((s, i) => <option key={s.name} value={i}>{s.name}</option>)}
          </select>
        </label>
        <label className="block text-xs" style={{ color: T.muted }}>Value ({sym})
          <input type="number" min="0" className={`${input} mt-1`} style={st} value={value} onChange={(e) => setValue(e.target.value)} data-testid="add-deal-value" />
        </label>
        <button data-testid="add-deal-submit" disabled={!name.trim()}
          onClick={() => onAdd({ name: name.trim(), segIdx: seg, value: Math.max(0, Number(value) || 0) })}
          className="w-full text-sm py-2.5 rounded-full disabled:opacity-50" style={{ background: T.ink, color: '#fff', fontWeight: 600 }}>
          Add to New
        </button>
      </div>
    </Sheet>
  );
}

export function DealDrawer({ deal, onClose }) {
  const { M, sym, moveDeal, actions } = useSsot();
  const seg = M.segments[deal.segIdx];
  const [label, color] = statusMeta(deal.status);
  const roles = M.key === 'b2c' ? ['Buyer', 'Influencer (partner or family)'] : seg.decides.split(/\s*\+\s*|\s*,\s*| or /).slice(0, 2);
  const contacts = [
    { name: 'Sam K.', role: roles[0] || 'Decision maker', state: 'Engaged' },
    { name: 'Robin T.', role: roles[1] || 'Day-to-day contact', state: deal.col >= 2 ? 'Engaged' : 'Not contacted' },
  ];
  const steps = [`${M.L.Leads.replace(/ies$/, 'y').replace(/s$/, '')} captured`, 'Fit checked by ARIA', 'First reply sent', `${M.L.meeting} booked`, M.L.proposal, M.boardStages[4], M.L.Won];
  const reached = deal.col === 5 ? 6 : deal.col + 1;
  const timeline = steps.slice(0, reached + 1).map((s, i) => ({ s, ago: Math.max(0, Math.round(deal.createdAgo * (1 - i / (reached + 1)))) }));
  const action = actions.find((a) => a.dealId === deal.id);
  return (
    <Sheet title={deal.name} sub={`${deal.segment} · ${fmtMoney(deal.value, sym)} · owner ${deal.owner.name}`} onClose={onClose} testid="deal-drawer">
      <div className="flex items-center gap-2 mb-5 flex-wrap">
        <span className="text-xs px-2.5 py-1 rounded-full" style={{ background: T.card, border: `1px solid ${T.line}`, color }} data-testid="deal-drawer-status">● {label}</span>
        <select value={deal.col} onChange={(e) => moveDeal(deal.id, Number(e.target.value))} data-testid="deal-drawer-stage"
          className="text-xs px-2.5 py-1 rounded-full outline-none" style={{ background: T.card, border: `1px solid ${T.line}`, color: T.ink }}>
          {M.boardStages.map((s, i) => <option key={s} value={i}>{`Move to ${s}`}</option>)}
        </select>
      </div>
      <Card className="mb-4">
        <div className="text-xs uppercase tracking-wider mb-3" style={{ color: T.muted, fontWeight: 600 }}>Contacts</div>
        {contacts.map((c) => (
          <div key={c.name} className="flex items-center justify-between py-1.5 text-sm">
            <span style={{ color: T.ink }}>{c.name} <span style={{ color: T.muted }}>· {c.role}</span></span>
            <span className="text-xs" style={{ color: c.state === 'Engaged' ? T.win : T.warn, fontWeight: 600 }}>{c.state}</span>
          </div>
        ))}
      </Card>
      <Card className="mb-4">
        <div className="text-xs uppercase tracking-wider mb-3" style={{ color: T.muted, fontWeight: 600 }}>Timeline</div>
        <ol className="space-y-2" data-testid="deal-timeline">
          {timeline.map((t, i) => (
            <li key={t.s} className="flex items-center gap-3 text-sm">
              <span className="w-2 h-2 rounded-full" style={{ background: i === timeline.length - 1 ? T.ink : T.line }} />
              <span className="flex-1" style={{ color: T.ink }}>{t.s}</span>
              <span className="text-xs" style={{ color: T.muted }}>{t.ago === 0 ? 'today' : `${t.ago}d ago`}</span>
            </li>
          ))}
        </ol>
      </Card>
      <Card style={action ? { borderColor: 'rgba(124,53,220,0.35)' } : undefined}>
        <div className="text-xs uppercase tracking-wider mb-2 inline-flex items-center gap-1.5" style={{ color: action ? T.aria : T.muted, fontWeight: 600 }}>
          {action && <Sparkles size={12} />} Next step
        </div>
        <div className="text-sm" style={{ color: T.ink }} data-testid="deal-next-step">
          {action ? `${action.title} — draft ready in ARIA actions.` : deal.col === 5 ? 'Hand over to onboarding and ask for a referral in 30 days.'
            : deal.status === 'at-risk' ? `Stuck ${deal.daysInStage} days — call ${contacts[0].name} and agree a date for the next step.`
            : `Keep momentum: confirm the next ${deal.col < 2 ? M.L.meeting.toLowerCase() : 'step'} this week.`}
        </div>
      </Card>
    </Sheet>
  );
}
