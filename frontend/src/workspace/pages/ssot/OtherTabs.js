import React from 'react';
import { CheckCircle2, AlertTriangle } from 'lucide-react';
import { T, Card, Takeaway, Num, Bar, RecordsTable, useSsot } from './ui';
import { fmtMoney, SEG_COLORS } from '../../demoData/ssotData';

export function SourceTable() {
  const { M, leads, k, openRecords } = useSsot();
  const rows = M.sources.map((s, i) => {
    const ls = leads.filter((l) => l.sourceIdx === i);
    const at = (n) => ls.filter((l) => l.stage >= n);
    return { s, i, ls, fit: at(1), qual: at(2), won: k.wonBySource[i] };
  });
  const best = [...rows].sort((a, b) => b.qual.length / b.ls.length - a.qual.length / a.ls.length)[0];
  const cell = (list, title, tid) => (
    <Num testid={tid} onClick={() => openRecords(title, 'leads', list)}>{list.length}</Num>
  );
  return (
    <Card testid="source-table">
      <Takeaway label="Where good leads come from"
        text={`${best.s} has the best quality: ${Math.round((best.qual.length / best.ls.length) * 100)}% of its ${M.L.leads} get qualified.`} />
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-[11px] uppercase tracking-wider" style={{ color: T.muted }}>
              {['Source', M.L.Leads, 'Good fit', 'Qualified', M.L.Won, 'Qualify rate'].map((h) => <th key={h} className="text-left py-2 pr-4 whitespace-nowrap">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.s} style={{ borderTop: `1px solid ${T.line}`, color: T.ink }}>
                <td className="py-2 pr-4 whitespace-nowrap" style={{ fontWeight: 600 }}>{r.s}</td>
                <td className="py-2 pr-4">{cell(r.ls, `${r.s} · ${M.L.leads}`, `src-${r.i}-leads`)}</td>
                <td className="py-2 pr-4">{cell(r.fit, `${r.s} · good fit`, `src-${r.i}-fit`)}</td>
                <td className="py-2 pr-4">{cell(r.qual, `${r.s} · qualified`, `src-${r.i}-qual`)}</td>
                <td className="py-2 pr-4" style={{ color: r.won.length ? T.win : T.muted, fontWeight: 600 }}>{cell(r.won, `${r.s} · ${M.L.won}`, `src-${r.i}-won`)}</td>
                <td className="py-2 pr-4" style={{ color: T.muted }}>{Math.round((r.qual.length / r.ls.length) * 100)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export function RevenueTab({ segments }) {
  const { M, k, sym, history, labels, openRecords, openDeal, periodWord } = useSsot();
  const vals = [...history.wonValue.slice(0, -1), k.wonValue];
  const max = Math.max(...vals);
  const bySeg = segments.map((s, i) => {
    const ds = k.won.filter((d) => d.segIdx === i);
    return { s, i, ds, v: ds.reduce((a, d) => a + d.value, 0) };
  });
  const top = [...bySeg].sort((a, b) => b.v - a.v)[0];
  return (
    <div className="space-y-6">
      <Card testid="revenue-monthly">
        <Takeaway label={`${M.L.Won} value per month`}
          text={`${fmtMoney(k.wonValue, sym)} ${M.L.won} in ${labels[5]} from ${k.won.length} ${M.L.deals} — ${k.wonValue >= Math.max(...vals.slice(0, 5)) ? 'the best of the last 6 months' : 'below the recent best'}.`} />
        <div className="h-44 flex items-end gap-3">
          {vals.map((v, i) => (
            <div key={i} className="flex-1 flex flex-col items-center justify-end h-full">
              {i === 5 ? <Num testid="revenue-current" className="text-xs mb-1 font-semibold" onClick={() => openRecords(`${M.L.Won} in ${labels[5]}`, 'deals', k.won)}>{fmtMoney(v, sym)}</Num>
                : <span className="text-xs mb-1" style={{ color: T.muted }}>{fmtMoney(v, sym)}</span>}
              <div className="w-full rounded-t-md ssot-rise" style={{ height: `${(v / max) * 80}%`, background: i === 5 ? T.win : '#D6D3D1' }} />
              <span className="text-[11px] mt-1.5" style={{ color: i === 5 ? T.ink : T.muted }}>{labels[i]}</span>
            </div>
          ))}
        </div>
      </Card>
      <Card testid="revenue-by-segment">
        <Takeaway label="By ideal customer" text={`${top.s.name} brought in ${fmtMoney(top.v, sym)} of ${fmtMoney(k.wonValue, sym)} ${periodWord}.`} />
        <div className="space-y-3">
          {bySeg.map((r) => (
            <div key={r.i}>
              <div className="flex justify-between text-xs mb-1">
                <span style={{ color: T.ink, fontWeight: 600 }}>{r.s.name}</span>
                <Num testid={`rev-seg-${r.i}`} style={{ color: T.ink, fontWeight: 600 }} onClick={() => openRecords(`${r.s.name} · ${M.L.won}`, 'deals', r.ds)}>{fmtMoney(r.v, sym)}</Num>
              </div>
              <Bar pct={k.wonValue ? (r.v / k.wonValue) * 100 : 0} color={SEG_COLORS[r.i]} />
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <Takeaway label={`${M.L.Deals} ${M.L.won} ${periodWord}`} text={`Average ${M.L.deal}: ${fmtMoney(k.wonValue / Math.max(1, k.won.length), sym)} · ${k.days} days to close.`} />
        <RecordsTable rows={k.won} kind="deals" onRowClick={openDeal} />
      </Card>
    </div>
  );
}

export function DataHealthTab() {
  const { M, k, leads, openRecords } = useSsot();
  const tools = [
    ['CRM', '2 min ago', 'ok', M.key === 'b2b' ? 'All deals and contacts synced' : 'All sales and customers synced'],
    ['Website forms', '1 min ago', 'ok', 'Every form captured'],
    [M.key === 'b2b' ? 'LinkedIn' : 'Instagram', '9 min ago', 'ok', M.key === 'b2b' ? 'Messages and ad leads synced' : 'DMs and ad enquiries synced'],
    ['Email & calendar', '4 min ago', 'ok', 'Replies and meetings tracked'],
    [M.key === 'b2b' ? 'Ads account' : 'WhatsApp Business', '3 days ago', 'warn', 'Connection expired — reconnect to keep source data'],
  ];
  const noPhone = leads.filter((_, i) => i % 23 === 5);
  const noNext = k.open.filter((d) => d.status === 'at-risk').slice(0, 3);
  return (
    <div className="space-y-6">
      <Card testid="data-health">
        <Takeaway label="Data health" text={`4 of 5 sources are in sync — reconnect ${tools[4][0]} so new ${M.L.leads} keep their source.`} />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {tools.map(([n, t, s, note]) => (
            <div key={n} className="rounded-xl p-3 flex items-start gap-3" style={{ background: T.soft, border: `1px solid ${s === 'ok' ? T.line : 'rgba(180,83,9,0.35)'}` }}>
              {s === 'ok' ? <CheckCircle2 size={16} style={{ color: T.win, marginTop: 2 }} /> : <AlertTriangle size={16} style={{ color: T.warn, marginTop: 2 }} />}
              <div>
                <div className="text-sm" style={{ color: T.ink, fontWeight: 600 }}>{n} <span className="text-xs" style={{ color: T.muted, fontWeight: 400 }}>· synced {t}</span></div>
                <div className="text-xs" style={{ color: s === 'ok' ? T.muted : T.warn }}>{note}</div>
              </div>
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <Takeaway label="Missing details" text="A few records need a quick fix before ARIA can act on them." />
        <ul className="space-y-2 text-sm" style={{ color: T.ink }}>
          <li><Num testid="dh-no-phone" style={{ fontWeight: 700 }} onClick={() => openRecords(`${M.L.Leads} with no phone number`, 'leads', noPhone)}>{noPhone.length}</Num> {M.L.leads} have no phone number</li>
          <li><Num testid="dh-no-next" style={{ fontWeight: 700 }} onClick={() => openRecords(`${M.L.Deals} with no next step`, 'deals', noNext)}>{noNext.length}</Num> at-risk {M.L.deals} have no next step booked</li>
        </ul>
      </Card>
    </div>
  );
}
