import React, { useState } from 'react';
import { X, Save, Loader2 } from 'lucide-react';

const MODELS = [['b2b', 'B2B'], ['b2c', 'B2C'], ['hybrid', 'Hybrid']];
const DEFAULT_ACV = { b2b: 36000, b2c: 90, hybrid: 4800 };
const DEFAULT_CYCLE = { b2b: 64, b2c: 7, hybrid: 30 };

export default function ProfileEditor({ profile, apiUrl, onSaved, onClose, T }) {
  const [draft, setDraft] = useState(() => JSON.parse(JSON.stringify(profile)));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }));
  const setIn = (k, i, field, v) => setDraft((d) => {
    const arr = [...d[k]];
    arr[i] = field ? { ...arr[i], [field]: v } : v;
    return { ...d, [k]: arr };
  });

  const save = async () => {
    setSaving(true); setError('');
    try {
      const r = await fetch(`${apiUrl}/api/enrich/profile`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ domain: profile.domain, profile: { ...draft, acv: Number(draft.acv) || profile.acv,
          products: draft.products.map((p) => ({ ...p, price: Number(p.price) || 0 })) } }),
      });
      if (!r.ok) throw new Error('save failed');
      const data = await r.json();
      onSaved(data.id, data.profile);
    } catch (_) {
      setError('Could not save right now — please try again.');
    } finally {
      setSaving(false);
    }
  };

  const input = 'w-full text-sm rounded-lg px-3 py-2 outline-none';
  const inputStyle = { background: T.canvas, color: T.ink, border: `1px solid ${T.line}` };
  const label = (t) => (
    <div className="text-[10px] uppercase tracking-[0.14em] mb-1.5" style={{ color: T.muted, fontWeight: 600 }}>{t}</div>
  );

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4" style={{ background: 'rgba(0,0,0,0.45)' }}
      data-testid="profile-editor">
      <div className="w-full max-w-[720px] max-h-[90vh] overflow-y-auto rounded-2xl p-6 space-y-5"
        style={{ background: T.card, border: `1px solid ${T.line}`, color: T.ink }}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="text-lg font-semibold" style={{ fontFamily: T.fontDisplay }}>Correct your company profile</div>
            <div className="text-sm mt-1" style={{ color: T.muted }}>
              Every tab regenerates from this. Saving creates a link that shows your edited version.
            </div>
          </div>
          <button onClick={onClose} data-testid="profile-editor-close" style={{ color: T.muted }}><X size={18} /></button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>{label('Company name')}
            <input className={input} style={inputStyle} value={draft.name} onChange={(e) => set('name', e.target.value)} data-testid="pe-name" />
          </div>
          <div>{label('Sells to')}
            <div className="flex gap-1.5">
              {MODELS.map(([k, l]) => (
                <button key={k} onClick={() => setDraft((d) => {
                  if (d.business_model === k) return d;
                  const acv = DEFAULT_ACV[k];
                  const ratio = acv / Math.max(1, Number(d.acv) || DEFAULT_ACV[d.business_model]);
                  return { ...d, business_model: k, acv, cycle_days: DEFAULT_CYCLE[k],
                    products: d.products.map((p) => ({ ...p, price: Math.max(5, Math.round((Number(p.price) || acv) * ratio)) })) };
                })} data-testid={`pe-model-${k}`}
                  className="flex-1 text-sm rounded-lg py-2"
                  style={{ background: draft.business_model === k ? T.accent : T.canvas, color: draft.business_model === k ? '#fff' : T.ink, border: `1px solid ${T.line}` }}>
                  {l}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div>{label('One-line description')}
          <input className={input} style={inputStyle} value={draft.summary} onChange={(e) => set('summary', e.target.value)} data-testid="pe-summary" />
        </div>

        <div>{label('Products or services · typical price (USD)')}
          <div className="space-y-2">
            {draft.products.map((p, i) => (
              <div key={i} className="grid grid-cols-[1fr_120px] gap-2">
                <input className={input} style={inputStyle} value={p.name} onChange={(e) => setIn('products', i, 'name', e.target.value)} data-testid={`pe-product-${i}`} />
                <input className={input} style={inputStyle} type="number" min="0" value={p.price} onChange={(e) => setIn('products', i, 'price', e.target.value)} data-testid={`pe-price-${i}`} />
              </div>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>{label('Buyer job titles')}
            <div className="space-y-2">
              {draft.personas.map((r, i) => (
                <input key={i} className={input} style={inputStyle} value={r} onChange={(e) => setIn('personas', i, null, e.target.value)} data-testid={`pe-persona-${i}`} />
              ))}
            </div>
          </div>
          <div>{label('Typical deal size (USD) · sales cycle (days)')}
            <div className="grid grid-cols-2 gap-2">
              <input className={input} style={inputStyle} type="number" value={draft.acv} onChange={(e) => set('acv', e.target.value)} data-testid="pe-acv" />
              <input className={input} style={inputStyle} type="number" value={draft.cycle_days} onChange={(e) => set('cycle_days', e.target.value)} data-testid="pe-cycle" />
            </div>
          </div>
        </div>

        <div>{label('Sample buyers · name · title · company')}
          <div className="space-y-2">
            {draft.contacts.map((c, i) => (
              <div key={i} className="grid grid-cols-3 gap-2">
                {['name', 'role', 'company'].map((f) => (
                  <input key={f} className={input} style={inputStyle} value={c[f]} onChange={(e) => setIn('contacts', i, f, e.target.value)} data-testid={`pe-contact-${i}-${f}`} />
                ))}
              </div>
            ))}
          </div>
        </div>

        {error && <div className="text-sm" style={{ color: T.danger }} data-testid="pe-error">{error}</div>}
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="text-sm px-4 py-2 rounded-lg" style={{ border: `1px solid ${T.line}`, color: T.muted }}>Cancel</button>
          <button onClick={save} disabled={saving} data-testid="pe-save"
            className="text-sm px-4 py-2 rounded-lg inline-flex items-center gap-2 font-semibold disabled:opacity-60"
            style={{ background: T.accent, color: '#fff' }}>
            {saving ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />} Save & update demo
          </button>
        </div>
      </div>
    </div>
  );
}
