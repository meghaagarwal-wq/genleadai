import React, { useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';
import api from '../../../config/api';
import { Card, V } from './ui';

const KINDS = { deals: 'Deals', leads: 'Leads', ad_spend: 'Ad spend (daily)', channel_costs: 'Channel costs',
  stage_history: 'Deal stage history', activities: 'Deal activity', orders: 'Orders and refunds', targets: 'Targets',
  fx_rates: 'Exchange rates', source_totals: "Your tools' own totals" };
const FORMATS = ['YYYY-MM-DD', 'DD/MM/YYYY', 'MM/DD/YYYY', 'DD-MM-YYYY'];

export function ImportPanel({ imports, onChanged }) {
  const [kind, setKind] = useState('deals');
  const [file, setFile] = useState(null);
  const [fmt, setFmt] = useState('YYYY-MM-DD');
  const [mapping, setMapping] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);
  useEffect(() => { setMapping(null); setPreview(null); }, [kind, file]);
  const form = () => {
    const f = new FormData();
    f.append('kind', kind); f.append('file', file); f.append('date_format', fmt);
    if (mapping) f.append('mapping', JSON.stringify(mapping));
    return f;
  };
  const run = async (path) => {
    setBusy(true);
    try {
      const r = await api.post(`/api/founder/import/${path}`, form(), { headers: { 'Content-Type': 'multipart/form-data' } });
      if (path === 'preview') { setPreview(r.data); setMapping(r.data.mapping); }
      else { toast.success(`Imported: ${r.data.created} new, ${r.data.updated} updated, ${r.data.errors} rows skipped`); setPreview(null); setFile(null); if (fileRef.current) fileRef.current.value = ''; onChanged(); }
    } catch (e) { toast.error(e.response?.data?.detail || 'Import failed'); } finally { setBusy(false); }
  };
  const undo = async (id) => {
    try { await api.post(`/api/founder/import/${id}/undo`); toast.success('Import undone'); onChanged(); }
    catch (e) { toast.error(e.response?.data?.detail || 'Could not undo'); }
  };
  const field = { background: V.bg, border: `1px solid ${V.line}`, color: V.ink };
  return (
    <Card testid="import-panel">
      <h2 className="text-lg" style={{ fontFamily: V.display }}>Import a CSV</h2>
      <p className="text-sm" style={{ color: V.muted }}>For any tool without a connection yet, including Tally. You see a preview before anything is saved, and every import can be undone.</p>
      <div className="mt-3 flex flex-wrap items-end gap-3 text-sm">
        <label>Type <select value={kind} onChange={(e) => setKind(e.target.value)} data-testid="import-kind" className="ml-1 rounded px-2 py-1" style={field}>
          {Object.entries(KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        <label>Dates <select value={fmt} onChange={(e) => setFmt(e.target.value)} data-testid="import-date-format" className="ml-1 rounded px-2 py-1" style={field}>
          {FORMATS.map((f) => <option key={f}>{f}</option>)}</select></label>
        <input ref={fileRef} type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] || null)} data-testid="import-file" aria-label="CSV file" />
        <button type="button" disabled={!file || busy} onClick={() => run('preview')} data-testid="import-preview" className="rounded-full px-4 py-1.5 disabled:opacity-50" style={{ border: `1px solid ${V.line}` }}>Preview</button>
      </div>
      {preview && (
        <div className="mt-4" data-testid="import-preview-result">
          <p className="text-sm font-medium">Column mapping</p>
          <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 text-sm">{Object.keys(preview.mapping).map((f) => (
            <label key={f} className="flex items-center justify-between gap-2">
              <span>{f}{preview.missing_fields.includes(f) && <span style={{ color: V.coral }}> *</span>}</span>
              <select value={mapping?.[f] || ''} onChange={(e) => setMapping({ ...mapping, [f]: e.target.value || null })} data-testid={`import-map-${f}`} className="rounded px-2 py-1" style={field}>
                <option value="">— not in file —</option>{preview.headers.map((h) => <option key={h}>{h}</option>)}</select>
            </label>))}</div>
          <p className="mt-3 text-sm" data-testid="import-preview-counts">{preview.valid_rows} of {preview.row_count} rows are ready. {preview.errors.length} have problems.</p>
          {preview.errors.length > 0 && <ul className="mt-1 max-h-32 overflow-y-auto text-xs" style={{ color: V.coral }} data-testid="import-row-errors">
            {preview.errors.slice(0, 50).map((e) => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul>}
          <div className="mt-3 flex gap-2">
            <button type="button" onClick={() => run('preview')} disabled={busy} data-testid="import-recheck" className="rounded-full px-4 py-1.5 text-sm" style={{ border: `1px solid ${V.line}` }}>Check again</button>
            <button type="button" onClick={() => run('commit')} disabled={busy || preview.missing_fields.length > 0 || !preview.valid_rows} data-testid="import-commit"
              className="rounded-full px-4 py-1.5 text-sm font-medium disabled:opacity-50" style={{ background: V.primary, color: 'var(--theme-bg)' }}>Import {preview.valid_rows} rows</button>
          </div>
        </div>
      )}
      {imports.length > 0 && (
        <ul className="mt-5 text-sm" data-testid="import-history">{imports.map((b) => (
          <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 py-2" style={{ borderTop: `1px solid ${V.line}` }}>
            <span>{KINDS[b.type] || b.type} · {b.filename} · {b.created} new, {b.updated} updated · {new Date(b.at).toLocaleString()}</span>
            {b.status === 'active'
              ? <button type="button" onClick={() => undo(b.id)} data-testid={`import-undo-${b.id}`} className="underline" style={{ color: V.coral }}>Undo</button>
              : <span style={{ color: V.muted }}>undone</span>}
          </li>))}</ul>
      )}
    </Card>
  );
}
