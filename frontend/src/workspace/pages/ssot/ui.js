import React, { createContext, useContext, useMemo, useState } from 'react';
import { X, Download, ArrowUpDown } from 'lucide-react';
import { fmtMoney } from '../../demoData/ssotData';

export const T = {
  canvas: '#F7F6F1', card: '#FFFFFF', soft: '#FBFAF6', ink: '#1C1917', muted: '#78716C', line: '#E7E5DE',
  aria: '#7C35DC', ariaSoft: 'rgba(124,53,220,0.10)', win: '#15803D', winSoft: 'rgba(21,128,61,0.10)',
  warn: '#B45309', warnSoft: 'rgba(180,83,9,0.10)', bad: '#B91C1C', badSoft: 'rgba(185,28,28,0.08)',
  serif: '"Fraunces", ui-serif, Georgia, serif', sans: '"Inter", system-ui, sans-serif',
};

export const Ctx = createContext(null);
export const useSsot = () => useContext(Ctx);

export function Card({ children, className = '', style, testid }) {
  return (
    <div className={`rounded-2xl p-5 ${className}`} style={{ background: T.card, border: `1px solid ${T.line}`, ...style }} data-testid={testid}>
      {children}
    </div>
  );
}

// Every section opens with a small label + a one-line takeaway in plain words.
export function Takeaway({ label, text, right, testid }) {
  return (
    <div className="flex items-end justify-between gap-3 flex-wrap mb-4">
      <div className="min-w-0">
        <div className="uppercase text-[10px] tracking-[0.16em] mb-1" style={{ color: T.muted, fontWeight: 600 }}>{label}</div>
        <h2 className="text-lg md:text-xl leading-snug" style={{ fontFamily: T.serif, color: T.ink, fontWeight: 600 }} data-testid={testid}>{text}</h2>
      </div>
      {right}
    </div>
  );
}

export function Num({ children, onClick, testid, style, className = '' }) {
  return (
    <button onClick={onClick} data-testid={testid}
      className={`tabular-nums hover:underline decoration-dotted underline-offset-4 text-left ${className}`}
      style={{ color: 'inherit', ...style }} title="Show the records behind this number">
      {children}
    </button>
  );
}

export function Spark({ values, color = T.muted, highlightLast = true, w = 96, h = 28 }) {
  const max = Math.max(...values), min = Math.min(...values);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * (w - 4) + 2, h - 3 - ((v - min) / (max - min || 1)) * (h - 6)]);
  return (
    <svg width={w} height={h} aria-hidden>
      <polyline points={pts.map((p) => p.join(',')).join(' ')} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
      {highlightLast && <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r="2.5" fill={color} />}
    </svg>
  );
}

export function Bar({ pct, color, bg = T.line, h = 6 }) {
  return (
    <div className="w-full rounded-full overflow-hidden" style={{ background: bg, height: h }}>
      <div className="h-full rounded-full ssot-grow" style={{ width: `${Math.max(0, Math.min(100, pct))}%`, background: color }} />
    </div>
  );
}

export function Sheet({ title, sub, onClose, children, testid = 'ssot-drawer', wide = false }) {
  return (
    <div className="fixed inset-0 z-[70] flex justify-end" style={{ background: 'rgba(28,25,23,0.35)' }} onClick={onClose}>
      <div className={`h-full w-full ${wide ? 'max-w-[760px]' : 'max-w-[560px]'} overflow-y-auto p-6 ssot-slide`}
        style={{ background: T.canvas, borderLeft: `1px solid ${T.line}` }} onClick={(e) => e.stopPropagation()} data-testid={testid}>
        <div className="flex items-start justify-between gap-4 mb-5">
          <div>
            <div className="text-xl" style={{ fontFamily: T.serif, color: T.ink, fontWeight: 600 }}>{title}</div>
            {sub && <div className="text-sm mt-1" style={{ color: T.muted }}>{sub}</div>}
          </div>
          <button onClick={onClose} data-testid="ssot-drawer-close" style={{ color: T.muted }}><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

const STATUS = { 'on-track': ['On track', T.win], slowing: ['Slowing', T.warn], 'at-risk': ['At risk', T.bad], won: ['Won', T.win] };
export const statusMeta = (s) => STATUS[s] || STATUS['on-track'];

export function RecordsTable({ rows, kind, onRowClick }) {
  const { M, sym } = useSsot();
  const cols = kind === 'deals'
    ? [['name', M.L.company], ['segment', 'Segment'], ['stageName', 'Stage'], ['value', 'Value'], ['daysInStage', 'Days in stage / to close'], ['ownerName', 'Owner'], ['statusLabel', 'Status']]
    : [['name', M.L.company], ['segment', 'Segment'], ['source', 'Source'], ['stageName', 'Furthest stage'], ['ownerName', 'Owner'], ['created', 'Created']];
  const data = useMemo(() => rows.map((r) => ({
    ...r, ownerName: r.owner.name, statusLabel: r.status ? statusMeta(r.status)[0] : '',
    stageName: kind === 'deals' ? M.boardStages[r.col] : r.stageName,
    daysInStage: kind === 'deals' && r.col === 5 ? r.cycleDays : r.daysInStage,
  })), [rows, kind, M]);
  const [sort, setSort] = useState([kind === 'deals' ? 'value' : 'createdAgo', kind === 'deals' ? -1 : 1]);
  const sorted = [...data].sort((a, b) => {
    const k = sort[0] === 'created' ? 'createdAgo' : sort[0];
    return (a[k] > b[k] ? 1 : a[k] < b[k] ? -1 : 0) * sort[1];
  });
  const csv = () => {
    const esc = (v) => `"${String(v).replace(/"/g, '""')}"`;
    const body = [cols.map((c) => c[1]).join(','), ...sorted.map((r) => cols.map(([k]) => esc(r[k])).join(','))].join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([body], { type: 'text/csv' }));
    a.download = `aria-${kind}.csv`;
    a.click();
  };
  return (
    <div>
      <div className="flex items-center justify-between mb-3">
        <div className="text-sm" style={{ color: T.muted }} data-testid="records-count">{rows.length} records · sample data</div>
        <button onClick={csv} data-testid="records-export-csv" className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full"
          style={{ border: `1px solid ${T.line}`, color: T.ink, background: T.card, fontWeight: 600 }}>
          <Download size={12} /> Export CSV
        </button>
      </div>
      <div className="rounded-xl overflow-x-auto" style={{ border: `1px solid ${T.line}`, background: T.card }}>
        <table className="w-full text-sm" data-testid="records-table">
          <thead>
            <tr style={{ background: T.soft }}>
              {cols.map(([k, l]) => (
                <th key={k} className="text-left px-3 py-2 whitespace-nowrap text-[11px] uppercase tracking-wider" style={{ color: T.muted }}>
                  <button onClick={() => setSort(([sk, d]) => [k, sk === k ? -d : 1])} data-testid={`sort-${k}`} className="inline-flex items-center gap-1">
                    {l} <ArrowUpDown size={10} />
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.map((r) => (
              <tr key={r.id} className={onRowClick ? 'cursor-pointer hover:bg-stone-50' : ''} onClick={() => onRowClick && onRowClick(r)}
                style={{ borderTop: `1px solid ${T.line}` }}>
                {cols.map(([k]) => (
                  <td key={k} className="px-3 py-2 whitespace-nowrap" style={{ color: k === 'name' ? T.ink : T.muted }}>
                    {k === 'value' ? fmtMoney(r.value, sym) : r[k]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function Avatar({ initials }) {
  return (
    <span className="inline-flex items-center justify-center w-6 h-6 rounded-full text-[10px]"
      style={{ background: T.soft, border: `1px solid ${T.line}`, color: T.ink, fontWeight: 700 }}>{initials}</span>
  );
}
