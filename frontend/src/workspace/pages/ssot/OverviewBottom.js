import React, { useState } from 'react';
import { Sparkles, Check, Edit2, Users, Clock, AlertTriangle, ChevronRight } from 'lucide-react';
import { T, Card, Takeaway, Num, Bar, Sheet, useSsot } from './ui';
import { fmtMoney, SEG_COLORS } from '../../demoData/ssotData';

export function IdealCustomers({ segments, setSegments }) {
  const { M, leads, k, sym, openRecords } = useSsot();
  const [editing, setEditing] = useState(false);
  const total = leads.length;
  const wins = k.won.length || 1;
  const rows = segments.map((s, i) => ({
    ...s, i, leads: leads.filter((l) => l.segIdx === i),
    leadShare: Math.round((leads.filter((l) => l.segIdx === i).length / total) * 100),
    winShare: Math.round((k.won.filter((d) => d.segIdx === i).length / wins) * 100),
  }));
  const top = [...rows].sort((a, b) => b.winShare - a.winShare)[0];
  const noun = M.key === 'b2b' ? 'companies' : '';
  return (
    <section data-testid="ideal-customers">
      <Takeaway label="Ideal customers" testid="ideal-customers-headline"
        text={`${top.name} ${noun} are ${top.leadShare}% of your ${M.L.leads} but ${top.winShare}% of your ${M.key === 'b2b' ? 'wins' : 'sales'}.`.replace('  ', ' ')}
        right={<button onClick={() => setEditing(true)} data-testid="edit-icp-btn" className="text-sm px-3 py-1.5 rounded-full inline-flex items-center gap-1.5"
          style={{ background: T.card, border: `1px solid ${T.line}`, color: T.ink, fontWeight: 600 }}><Edit2 size={13} /> Edit profile</button>} />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {rows.map((s) => (
          <Card key={s.i} testid={`segment-${s.i}`} style={{ borderTop: `3px solid ${SEG_COLORS[s.i]}` }}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-base" style={{ fontFamily: T.serif, color: T.ink, fontWeight: 600 }}>{s.name}</div>
                <div className="text-xs" style={{ color: T.muted }}>{s.band}</div>
              </div>
              <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: `${SEG_COLORS[s.i]}1A`, color: SEG_COLORS[s.i], fontWeight: 700 }}>{s.fit}</span>
            </div>
            <div className="mt-4 space-y-2">
              <div>
                <div className="flex justify-between text-xs mb-1" style={{ color: T.muted }}>
                  <span>Share of {M.L.leads}</span>
                  <Num testid={`segment-${s.i}-leads`} style={{ color: T.ink, fontWeight: 600 }}
                    onClick={() => openRecords(`${s.name} · ${M.L.leads}`, 'leads', s.leads)}>{s.leadShare}%</Num>
                </div>
                <Bar pct={s.leadShare} color="#A8A29E" />
              </div>
              <div>
                <div className="flex justify-between text-xs mb-1" style={{ color: T.muted }}>
                  <span>Share of {M.key === 'b2b' ? 'wins' : 'sales'}</span>
                  <Num testid={`segment-${s.i}-wins`} style={{ color: T.ink, fontWeight: 600 }}
                    onClick={() => openRecords(`${s.name} · ${M.L.won}`, 'deals', k.won.filter((d) => d.segIdx === s.i))}>{s.winShare}%</Num>
                </div>
                <Bar pct={s.winShare} color={SEG_COLORS[s.i]} />
              </div>
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
              <div className="col-span-2"><dt style={{ color: T.muted }}>Who decides</dt><dd style={{ color: T.ink, fontWeight: 600 }}>{s.decides}</dd></div>
              <div><dt style={{ color: T.muted }}>Average {M.L.deal}</dt><dd style={{ color: T.ink, fontWeight: 600 }}>{fmtMoney(s.avgDeal, sym)}</dd></div>
              <div><dt style={{ color: T.muted }}>Time to close</dt><dd style={{ color: T.ink, fontWeight: 600 }}>{s.days} days</dd></div>
              <div className="col-span-2"><dt style={{ color: T.muted }}>Why they buy</dt><dd style={{ color: T.ink }}>{s.why}</dd></div>
            </dl>
          </Card>
        ))}
      </div>
      {editing && <EditSegments segments={segments} onClose={() => setEditing(false)} onSave={(s) => { setSegments(s); setEditing(false); }} />}
    </section>
  );
}

function EditSegments({ segments, onClose, onSave }) {
  const [draft, setDraft] = useState(segments.map((s) => ({ ...s })));
  const set = (i, f, v) => setDraft((d) => d.map((s, j) => (j === i ? { ...s, [f]: v } : s)));
  const input = 'w-full text-sm rounded-lg px-3 py-2 outline-none mt-1';
  const st = { background: T.card, border: `1px solid ${T.line}`, color: T.ink };
  return (
    <Sheet title="Edit ideal customer profile" sub="Changes update this demo only." onClose={onClose} testid="edit-icp-sheet">
      <div className="space-y-5">
        {draft.map((s, i) => (
          <Card key={i} style={{ borderTop: `3px solid ${SEG_COLORS[i]}` }}>
            {[['name', 'Segment'], ['band', 'Size or age band'], ['fit', 'Fit badge'], ['decides', 'Who decides'], ['why', 'Why they buy']].map(([f, l]) => (
              <label key={f} className="block text-xs mb-2" style={{ color: T.muted }}>{l}
                <input className={input} style={st} value={s[f]} onChange={(e) => set(i, f, e.target.value)} data-testid={`icp-${i}-${f}`} />
              </label>
            ))}
            <div className="grid grid-cols-2 gap-2">
              <label className="block text-xs" style={{ color: T.muted }}>Average deal
                <input type="number" className={input} style={st} value={s.avgDeal} onChange={(e) => set(i, 'avgDeal', Number(e.target.value) || 0)} data-testid={`icp-${i}-avgDeal`} />
              </label>
              <label className="block text-xs" style={{ color: T.muted }}>Days to close
                <input type="number" className={input} style={st} value={s.days} onChange={(e) => set(i, 'days', Number(e.target.value) || 0)} data-testid={`icp-${i}-days`} />
              </label>
            </div>
          </Card>
        ))}
        <button onClick={() => onSave(draft)} data-testid="icp-save" className="w-full text-sm py-2.5 rounded-full" style={{ background: T.ink, color: '#fff', fontWeight: 600 }}>
          Save profile
        </button>
      </div>
    </Sheet>
  );
}

const KIND = { quiet: ['Going quiet', T.warn], close: ['Ready to close', T.win], hot: ['Hot lead', T.aria] };

export function AriaActions({ actions, approved, onApprove, actionsRef }) {
  const { sym, openDeal, deals } = useSsot();
  const [open, setOpen] = useState(null);
  const total = actions.filter((a) => !approved[a.id]).reduce((a, x) => a + x.value, 0);
  const left = actions.filter((a) => !approved[a.id]).length;
  return (
    <section ref={actionsRef} data-testid="aria-actions">
      <Takeaway label="ARIA actions"
        text={!actions.length ? 'No drafted actions right now — ARIA will add new ones as things change.' : left ? `${left} drafted ${left === 1 ? `action is ready — it touches` : 'actions are ready — together they touch'} ${fmtMoney(total, sym)} of pipeline.` : 'All drafted actions are approved — ARIA will report back on replies.'} />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {actions.map((a) => {
          const [kl, kc] = KIND[a.kind];
          const done = approved[a.id];
          const deal = deals.find((d) => d.id === a.dealId);
          return (
            <Card key={a.id} testid={`action-${a.kind}`} style={{ borderColor: done ? 'rgba(21,128,61,0.4)' : 'rgba(124,53,220,0.3)' }}>
              <div className="flex items-center justify-between">
                <span className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: `${kc}14`, color: kc, fontWeight: 700 }}>{kl}</span>
                <Num testid={`action-${a.kind}-value`} className="text-sm" style={{ color: T.ink, fontWeight: 600 }} onClick={() => deal && openDeal(deal)}>
                  {fmtMoney(a.value, sym)}
                </Num>
              </div>
              <div className="text-sm mt-3" style={{ color: T.ink, fontWeight: 600 }}>{a.title}</div>
              <div className="text-xs mt-1" style={{ color: T.muted }}>{a.reason}</div>
              {open === a.id && (
                <div className="mt-3 rounded-lg p-3 text-xs whitespace-pre-line" style={{ background: T.soft, border: `1px solid ${T.line}`, color: T.ink }} data-testid={`action-${a.kind}-draft`}>
                  <div style={{ color: T.muted }}>To: {a.to}</div>
                  {a.subject && <div className="mb-2" style={{ color: T.muted }}>Subject: {a.subject}</div>}
                  {a.body}
                </div>
              )}
              <div className="flex gap-2 mt-4">
                <button onClick={() => setOpen(open === a.id ? null : a.id)} data-testid={`action-${a.kind}-review`}
                  className="flex-1 text-sm py-2 rounded-full" style={{ border: `1px solid ${T.line}`, color: T.ink, background: T.card, fontWeight: 600 }}>
                  {open === a.id ? 'Hide draft' : 'Review'}
                </button>
                <button onClick={() => onApprove(a.id)} disabled={done} data-testid={`action-${a.kind}-approve`}
                  className="flex-1 text-sm py-2 rounded-full inline-flex items-center justify-center gap-1.5"
                  style={{ background: done ? T.win : T.aria, color: '#fff', fontWeight: 600 }}>
                  {done ? <><Check size={14} /> Approved</> : <><Sparkles size={13} /> Approve</>}
                </button>
              </div>
            </Card>
          );
        })}
      </div>
    </section>
  );
}

export function ProcessMap() {
  const { M, P, k, openRecords, leads } = useSsot();
  const steps = M.process.map(([name, took, target, dTook, dTarget, owner, aria], i) => ({
    name, took, target, ratio: dTarget ? dTook / dTarget : 0, owner, aria,
    inN: P.funnel[[0, 1, 1, 2, 3, 4, 5][i]], i,
  }));
  const worst = steps.reduce((b, s) => (s.ratio > b.ratio ? s : b), steps[0]);
  const stageFor = [0, 1, 1, 2, 3, 4, 5];
  return (
    <section data-testid="process-map">
      <Takeaway label="Sales process"
        text={`${worst.name} takes ${worst.took} against a ${worst.target.replace(/ days?$/, '-day')} target — that's where ${M.L.deals} stall.`} />
      <div className="overflow-x-auto pb-2">
        <div className="flex items-stretch gap-1.5">
          {steps.map((s, i) => {
            const bad = s === worst;
            const slow = !bad && s.ratio > 1;
            return (
              <React.Fragment key={s.name}>
                <Card testid={`process-step-${i}`} className="flex-1 min-w-[160px] !p-3.5"
                  style={{ borderColor: bad ? T.bad : T.line, background: bad ? '#FEF6F6' : T.card }}>
                  <div className="text-[10px] uppercase tracking-wider" style={{ color: T.muted, fontWeight: 600 }}>Step {i + 1}</div>
                  <div className="text-sm mt-0.5" style={{ color: T.ink, fontWeight: 700 }}>{s.name}</div>
                  <div className="mt-3 flex items-center gap-1.5 text-xs" style={{ color: bad ? T.bad : slow ? T.warn : T.ink, fontWeight: 600 }}>
                    <Clock size={12} /> {s.took} <span style={{ color: T.muted, fontWeight: 500 }}>/ target {s.target}</span>
                  </div>
                  <div className="mt-1.5 flex items-center gap-1.5 text-xs" style={{ color: T.muted }}><Users size={12} /> {s.owner}</div>
                  <Num testid={`process-step-${i}-volume`} className="mt-1.5 text-xs" style={{ color: T.muted }}
                    onClick={() => openRecords(`${s.name} · ${M.L.leads}`, 'leads', leads.filter((l) => l.stage >= stageFor[i]))}>
                    {s.inN} {M.L.leads} reached
                  </Num>
                  <div className="mt-3 flex flex-wrap gap-1">
                    {s.aria && <span className="text-[10px] px-2 py-0.5 rounded-full inline-flex items-center gap-1" style={{ background: T.ariaSoft, color: T.aria, fontWeight: 700 }}><Sparkles size={10} /> ARIA automates</span>}
                    {bad && <span className="text-[10px] px-2 py-0.5 rounded-full inline-flex items-center gap-1" style={{ background: T.badSoft, color: T.bad, fontWeight: 700 }} data-testid="process-bottleneck"><AlertTriangle size={10} /> Bottleneck</span>}
                  </div>
                </Card>
                {i < steps.length - 1 && <div className="flex items-center" style={{ color: T.line }}><ChevronRight size={18} /></div>}
              </React.Fragment>
            );
          })}
        </div>
      </div>
      <div className="text-xs mt-2" style={{ color: T.muted }}>
        Total: {k.days} days to close against a {M.targets.days}-day target.
      </div>
    </section>
  );
}
