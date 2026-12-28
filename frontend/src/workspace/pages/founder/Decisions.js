import React, { useState } from 'react';
import { toast } from 'sonner';
import api from '../../../config/api';
import { Card, V } from './ui';

function Decision({ d, isDemo, canAct, onChanged }) {
  const [open, setOpen] = useState(false);
  const [subject, setSubject] = useState(d.draft?.subject || '');
  const [body, setBody] = useState(d.draft?.body || '');
  const [busy, setBusy] = useState(false);
  const act = async (action) => {
    setBusy(true);
    try {
      await api.post('/api/founder/decisions/act', { key: d.key, action, subject, body, days: 3 });
      toast.success(action === 'snooze' ? 'Snoozed for 3 days' : 'Approved. The email went through your approval queue.');
      onChanged();
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Could not complete that');
    } finally { setBusy(false); }
  };
  const id = d.key.replace(/[^a-z0-9]/gi, '-');
  return (
    <li data-testid={`decision-${id}`} className="py-4" style={{ borderTop: `1px solid ${V.line}` }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-medium" style={{ color: V.ink }}>{d.title}</p>
          <p className="text-sm" style={{ color: V.muted }}>{d.reason}</p>
        </div>
        <div className="flex items-center gap-3">
          {d.money && <span className="font-semibold" data-testid={`decision-${id}-money`}>{d.money.display}</span>}
          {d.draft ? (
            <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} data-testid={`decision-${id}-toggle`}
              className="rounded-full px-3 py-1 text-sm" style={{ border: `1px solid ${V.line}` }}>{open ? 'Hide draft' : 'Open draft'}</button>
          ) : canAct && (
            <button type="button" disabled={busy} onClick={() => act('snooze')} data-testid={`decision-${id}-snooze`}
              className="rounded-full px-3 py-1 text-sm" style={{ border: `1px solid ${V.line}` }}>Snooze</button>
          )}
        </div>
      </div>
      {open && (
        <div className="mt-3 space-y-2">
          <label className="block text-xs" style={{ color: V.muted }}>To: {d.contact_name ? `${d.contact_name} · ` : ''}{d.contact_email || 'no email on record'}</label>
          <input value={subject} onChange={(e) => setSubject(e.target.value)} data-testid={`decision-${id}-subject`}
            aria-label="Subject" className="w-full rounded-lg px-3 py-2 text-sm"
            style={{ background: V.bg, border: `1px solid ${V.line}`, color: V.ink }} />
          <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={6} data-testid={`decision-${id}-body`}
            aria-label="Email" className="w-full rounded-lg px-3 py-2 text-sm"
            style={{ background: V.bg, border: `1px solid ${V.line}`, color: V.ink }} />
          {canAct && (
            <div className="flex gap-2">
              <button type="button" disabled={busy || isDemo} onClick={() => act('approve')} data-testid={`decision-${id}-approve`}
                className="rounded-full px-4 py-1.5 text-sm font-medium disabled:opacity-50"
                style={{ background: V.primary, color: 'var(--theme-bg)' }}>Approve email</button>
              <button type="button" disabled={busy} onClick={() => act('snooze')} data-testid={`decision-${id}-snooze`}
                className="rounded-full px-4 py-1.5 text-sm" style={{ border: `1px solid ${V.line}` }}>Snooze</button>
              {isDemo && <span className="self-center text-xs" style={{ color: V.muted }}>Sample data: nothing is sent.</span>}
            </div>
          )}
        </div>
      )}
    </li>
  );
}

export function DecisionList({ decisions, isDemo, canAct, onChanged }) {
  return (
    <Card testid="decisions">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>
        {decisions.length ? `${decisions.length} ${decisions.length > 1 ? 'things need' : 'thing needs'} you today` : 'Nothing is waiting for you'}
      </h2>
      <p className="text-sm" style={{ color: V.muted }}>Ordered by money at stake. Nothing goes out until you approve it.</p>
      <ul className="mt-2">{decisions.map((d) => <Decision key={d.key} d={d} isDemo={isDemo} canAct={canAct} onChanged={onChanged} />)}</ul>
    </Card>
  );
}
