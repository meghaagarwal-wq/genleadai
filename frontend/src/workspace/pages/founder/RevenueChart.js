import React from 'react';
import { V } from './ui';

export function RevenueChart({ points, target, forecast }) {
  if (!points?.length) return null;
  const W = 640, H = 180, P = 8;
  const max = Math.max(target || 0, forecast || 0, ...points.map((p) => p.actual_minor || 0)) || 1;
  const x = (i) => P + (i / (points.length - 1 || 1)) * (W - 2 * P);
  const y = (v) => H - P - (v / max) * (H - 2 * P);
  const actual = points.filter((p) => p.actual_minor != null);
  const path = actual.map((p, i) => `${i ? 'L' : 'M'}${x(i)},${y(p.actual_minor)}`).join(' ');
  const last = actual.length - 1;
  return (
    <>
    <svg viewBox={`0 0 ${W} ${H}`} className="mt-4 w-full h-44" role="img" data-testid="today-chart-svg"
      aria-label="Revenue so far, target and forecast for this month">
      {target ? <line x1={P} x2={W - P} y1={y(target)} y2={y(target)} stroke={V.muted} strokeDasharray="4 4" /> : null}
      <path d={path} fill="none" stroke={V.primary} strokeWidth="2.5" />
      {forecast != null && last >= 0 && (
        <>
          <line x1={x(last)} y1={y(actual[last].actual_minor)} x2={x(points.length - 1)} y2={y(forecast)}
            stroke={V.primary} strokeWidth="2" strokeDasharray="2 5" />
        </>
      )}
    </svg>
    <p className="mt-1 flex flex-wrap gap-4 text-xs" style={{ color: V.muted }} data-testid="today-chart-legend">
      <span><span aria-hidden style={{ color: V.primary }}>━</span> Revenue so far</span>
      <span><span aria-hidden style={{ color: V.primary }}>┄</span> Forecast to month end</span>
      {target ? <span><span aria-hidden>╌</span> Target</span> : null}
    </p>
    </>
  );
}
