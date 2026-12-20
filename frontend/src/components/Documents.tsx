import { useEffect, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { bank, type ContractDoc, type StatementDoc } from '../services/larisaBackend';
import { IClose } from './Icons';

const fmt = (n: number) => n.toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dayText = (iso: string) => new Date(iso).toLocaleDateString('ro-RO');
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return createPortal(
    <div className="print-host fixed inset-0 z-[80] grid place-items-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label={title} onClick={onClose}>
      <div className="print-area max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="no-print mb-3 flex items-center justify-end gap-3">
          <button type="button" className="btn btn-ruby !px-4 !py-2 !text-[13px]" onClick={() => window.print()}>
            Printează / PDF
          </button>
          <button type="button" onClick={onClose} aria-label="Închide">
            <IClose size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

export function ContractModal({ kind, id, onClose }: { kind: 'credit' | 'card' | 'deposit'; id: string; onClose: () => void }) {
  const [doc, setDoc] = useState<ContractDoc | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    bank.contract(kind, id).then(setDoc).catch((e: Error) => setError(e.message));
  }, [kind, id]);

  return (
    <Sheet title="Contract" onClose={onClose}>
      {error && <p className="text-sm font-semibold text-ruby">{error}</p>}
      {doc && (
        <article className="text-sm leading-relaxed">
          <header className="mb-4 border-b border-line pb-3">
            <div className="text-xs uppercase tracking-wider text-muted">Nistru Banca · demo</div>
            <h2 className="f-head text-xl font-bold">{doc.title}</h2>
            <div className="text-muted">
              Nr. {doc.number} · {doc.date}
            </div>
          </header>
          {doc.sections.map((s) => (
            <section key={s.heading} className="mb-3">
              <h3 className="font-bold">{s.heading}</h3>
              <ul className="list-disc pl-5">
                {s.lines.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </section>
          ))}
          <footer className="mt-4 border-t border-line pt-3 font-semibold">{doc.signed}</footer>
          <p className="mt-2 text-xs text-muted">Document de demonstrație. Banca și toate valorile sunt fictive.</p>
        </article>
      )}
    </Sheet>
  );
}

const CURRENCIES = ['MDL', 'EUR', 'USD', 'RON'];

export function StatementModal({ onClose }: { onClose: () => void }) {
  const today = new Date();
  const [currency, setCurrency] = useState('MDL');
  const [from, setFrom] = useState(iso(new Date(today.getFullYear(), today.getMonth(), 1)));
  const [to, setTo] = useState(iso(today));
  const [doc, setDoc] = useState<StatementDoc | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    bank.statement(currency, from, to).then(setDoc).catch((e: Error) => { setDoc(null); setError(e.message); });
  }, [currency, from, to]);

  const preset = (kind: 'this' | 'last' | '30') => {
    const now = new Date();
    if (kind === 'this') [setFrom(iso(new Date(now.getFullYear(), now.getMonth(), 1))), setTo(iso(now))];
    if (kind === 'last') [setFrom(iso(new Date(now.getFullYear(), now.getMonth() - 1, 1))), setTo(iso(new Date(now.getFullYear(), now.getMonth(), 0)))];
    if (kind === '30') [setFrom(iso(new Date(now.getTime() - 29 * 86400000))), setTo(iso(now))];
  };

  const downloadCsv = () => {
    if (!doc) return;
    const lines = ['Data;Descriere;Debit;Credit;Sold', ...doc.rows.map((r) => [dayText(r.created_at), `"${r.description.replace(/"/g, '""')}"`, r.amount < 0 ? fmt(-r.amount) : '', r.amount > 0 ? fmt(r.amount) : '', fmt(r.balance_after)].join(';'))];
    const url = URL.createObjectURL(new Blob(['﻿' + lines.join('\n')], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `extras_${currency}_${from}_${to}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const field = 'rounded-lg border border-line px-2 py-1 text-sm';
  return (
    <Sheet title="Extras de cont" onClose={onClose}>
      <div className="no-print mb-3 flex flex-wrap items-center gap-2 text-sm">
        <select className={field} value={currency} onChange={(e) => setCurrency(e.target.value)} aria-label="Valuta">
          {CURRENCIES.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <input type="date" className={field} value={from} max={to} onChange={(e) => setFrom(e.target.value)} aria-label="De la" />
        <input type="date" className={field} value={to} min={from} onChange={(e) => setTo(e.target.value)} aria-label="Până la" />
        <button type="button" className="navbtn font-bold" onClick={() => preset('this')}>Luna aceasta</button>
        <button type="button" className="navbtn font-bold" onClick={() => preset('last')}>Luna trecută</button>
        <button type="button" className="navbtn font-bold" onClick={() => preset('30')}>30 zile</button>
        <button type="button" className="navbtn font-bold" onClick={downloadCsv} disabled={!doc}>CSV</button>
      </div>
      {error && <p className="text-sm font-semibold text-ruby">{error}</p>}
      {doc && (
        <article className="text-sm">
          <header className="mb-3 border-b border-line pb-3">
            <div className="text-xs uppercase tracking-wider text-muted">Nistru Banca · demo</div>
            <h2 className="f-head text-xl font-bold">Extras de cont {doc.currency}</h2>
            <div>{doc.holder} · {doc.iban}</div>
            <div className="text-muted">Perioada {dayText(doc.date_from)} – {dayText(doc.date_to)}</div>
          </header>
          <div className="mb-3 grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4">
            <div><div className="text-xs text-muted">Sold inițial</div><b>{fmt(doc.opening)}</b></div>
            <div><div className="text-xs text-muted">Intrări</div><b>{fmt(doc.credits)}</b></div>
            <div><div className="text-xs text-muted">Ieșiri</div><b>{fmt(doc.debits)}</b></div>
            <div><div className="text-xs text-muted">Sold final</div><b>{fmt(doc.closing)}</b></div>
          </div>
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-line text-left">
                <th className="py-1">Data</th>
                <th>Descriere</th>
                <th className="text-right">Debit</th>
                <th className="text-right">Credit</th>
                <th className="text-right">Sold</th>
              </tr>
            </thead>
            <tbody>
              {doc.rows.length === 0 && (
                <tr><td colSpan={5} className="py-3 text-muted">Nicio operațiune în această perioadă.</td></tr>
              )}
              {doc.rows.map((r, i) => (
                <tr key={i} className="border-b border-line/60 align-top">
                  <td className="py-1 pr-2 whitespace-nowrap">{dayText(r.created_at)}</td>
                  <td className="pr-2">{r.description}</td>
                  <td className="text-right">{r.amount < 0 ? fmt(-r.amount) : ''}</td>
                  <td className="text-right">{r.amount > 0 ? fmt(r.amount) : ''}</td>
                  <td className="text-right">{fmt(r.balance_after)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">Generat la {new Date(doc.generated_at).toLocaleString('ro-RO')}. Document de demonstrație.</p>
        </article>
      )}
    </Sheet>
  );
}
