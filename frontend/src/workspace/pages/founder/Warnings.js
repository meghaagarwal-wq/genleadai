import React from 'react';
import { Link } from 'react-router-dom';
import { Card, V } from './ui';

function Warning({ w, view }) {
  const id = w.key.replace(/[^a-z0-9]/gi, '-');
  const high = w.severity === 'high' && !w.held;
  return (
    <li data-testid={`warning-${id}`} className="flex flex-wrap items-start justify-between gap-3 py-3"
      style={{ borderTop: `1px solid ${V.line}`, opacity: w.held ? 0.7 : 1 }}>
      <div className="min-w-0">
        <p className="font-medium" style={{ color: high ? V.coral : V.ink }}>
          <span aria-hidden style={{ color: V.coral }}>{w.held ? '◷ ' : '▲ '}</span>{w.title}
        </p>
        <p className="text-sm" style={{ color: V.muted }}>{w.detail}</p>
        {w.held && <p data-testid={`warning-${id}-held`} className="mt-1 text-xs" style={{ color: V.muted }}>{w.held} Not emailed until then.</p>}
      </div>
      <Link to={`${w.link}${view ? `?view=${view}` : ''}`} data-testid={`warning-${id}-link`} className="text-sm underline whitespace-nowrap" style={{ color: V.primary }}>Look into it</Link>
    </li>
  );
}

export function WarningList({ warnings, view }) {
  if (!warnings?.length) return null;
  return (
    <Card testid="today-warnings" className="mb-6" style={{ borderColor: V.coral }}>
      <h2 className="text-lg" style={{ fontFamily: V.display }}>Early warnings</h2>
      <p className="text-sm" style={{ color: V.muted }}>Checked against the same figures as this page, so you can act before month end.</p>
      <ul className="mt-2">{warnings.map((w) => <Warning key={w.key} w={w} view={view} />)}</ul>
    </Card>
  );
}
