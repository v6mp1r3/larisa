import { useState } from 'react';
import type { BackendRequest } from '../services/larisaBackend';

interface Props {
  requests: BackendRequest[];
  /** The operator confirms: the bank does the request. Resolves when it is done. */
  onApprove: (requestId: string) => Promise<void>;
  /** The operator does not confirm. The reason, if any, goes to the customer. */
  onReject: (requestId: string, note: string) => Promise<void>;
}

const DONE_LABEL: Record<string, string> = {
  approved: 'Confirmată',
  rejected: 'Respinsă',
  failed: 'Confirmată, dar banca nu a putut-o face',
};

/**
 * Requests that Larisa prepared with the customer: a credit, a deposit, a transfer.
 * Nothing happens in the bank until the operator confirms. The customer is told in the chat either way.
 */
export function RequestPanel({ requests, onApprove, onReject }: Props) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);

  if (requests.length === 0) return null;

  const run = async (id: string, action: () => Promise<void>) => {
    setBusyId(id);
    setError(null);
    try {
      await action();
      setRejectingId(null);
      setNote('');
    } catch (e) {
      setError(e instanceof Error && e.message ? e.message : 'Nu am putut trimite decizia. Încearcă din nou.');
    } finally {
      setBusyId(null);
    }
  };

  const open = requests.filter((r) => r.status === 'pending' || r.status === 'approving');
  const decided = requests.filter((r) => r.status !== 'pending' && r.status !== 'approving');

  return (
    <div className="space-y-3 border-t border-ruby/25 bg-[#FDF1F3] px-4 py-3" aria-label="Cereri de confirmat">
      {open.map((r) => (
        <div key={r.id} className="rounded-[12px] border border-ruby/40 bg-white p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-ruby">Cerere de confirmat</div>
            <div className="text-[11px] text-muted">Clientul a confirmat. Nu s-a făcut încă nicio operațiune</div>
          </div>
          <div className="f-head mt-1 text-[16px] font-bold text-ink">{r.title}</div>
          <dl className="mt-2 divide-y divide-line text-[13px]">
            {r.rows.map((row) => (
              <div key={row.label} className="flex justify-between gap-4 py-1.5">
                <dt className="text-muted">{row.label}</dt>
                <dd className="f-mono text-right font-medium text-ink">{row.value}</dd>
              </div>
            ))}
          </dl>

          {r.status === 'approving' ? (
            <div className="mt-3 text-[13px] font-medium text-muted">Se procesează la bancă…</div>
          ) : rejectingId === r.id ? (
            <div className="mt-3 space-y-2">
              <label className="block text-[12px] font-medium text-muted" htmlFor={`note-${r.id}`}>
                Motiv (îl vede clientul, nu e obligatoriu)
              </label>
              <textarea
                id={`note-${r.id}`}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={300}
                rows={2}
                className="w-full rounded-[10px] border border-line px-3 py-2 text-[13px] outline-none focus:border-ruby"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busyId === r.id}
                  onClick={() => void run(r.id, () => onReject(r.id, note))}
                  className="rounded-full bg-ink px-4 py-2 text-[13px] font-semibold text-white disabled:opacity-50"
                >
                  Trimite refuzul
                </button>
                <button
                  type="button"
                  disabled={busyId === r.id}
                  onClick={() => setRejectingId(null)}
                  className="rounded-full border border-line px-4 py-2 text-[13px] font-semibold text-ink disabled:opacity-50"
                >
                  Înapoi
                </button>
              </div>
            </div>
          ) : (
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busyId === r.id}
                onClick={() => void run(r.id, () => onApprove(r.id))}
                className="rounded-full bg-ruby px-5 py-2 text-[13.5px] font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
              >
                {busyId === r.id ? 'Se procesează…' : 'Confirmă cererea'}
              </button>
              <button
                type="button"
                disabled={busyId === r.id}
                onClick={() => {
                  setRejectingId(r.id);
                  setError(null);
                }}
                className="rounded-full border border-ruby/40 bg-white px-5 py-2 text-[13.5px] font-semibold text-ruby transition hover:bg-ruby/5 disabled:opacity-50"
              >
                Nu confirm
              </button>
            </div>
          )}
        </div>
      ))}

      {error && <div role="alert" className="text-[13px] font-medium text-ruby">{error}</div>}

      {decided.length > 0 && (
        <ul className="space-y-1 text-[12.5px] text-muted">
          {decided.map((r) => (
            <li key={r.id}>
              <span className="font-semibold text-ink">{DONE_LABEL[r.status] ?? r.status}:</span> {r.title}
              {r.note ? ` · ${r.note}` : ''}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
