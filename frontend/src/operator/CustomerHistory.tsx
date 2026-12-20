import { useEffect, useState } from 'react';
import {
  operatorGetSession,
  operatorHistory,
  type BackendSessionDetail,
  type ChatListItem,
  type HistoryFilters,
} from '../services/larisaBackend';

const DEPARTMENT_NAMES: Record<string, string> = {
  CARD: 'Carduri',
  CREDIT: 'Credite',
  TRANSFER: 'Transferuri',
  FRAUD: 'Fraudă',
  ACCOUNT: 'Conturi',
  APP: 'Aplicație',
  HUMAN: 'Operator',
  NONE: 'Altele',
};

const STATUS_LABEL: Record<ChatListItem['status'], string> = {
  active: 'Activă',
  escalated: 'Escaladată',
  resolved: 'Rezolvată',
};

const STATUS_TONE: Record<ChatListItem['status'], string> = {
  active: 'bg-[#EAF7F0] text-[#1E7A4C]',
  escalated: 'bg-[#FDF1F3] text-ruby',
  resolved: 'bg-warm text-muted',
};

function formatWhen(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const day = d.toLocaleDateString('ro-RO', { day: '2-digit', month: 'short', year: 'numeric' });
  const time = d.toLocaleTimeString('ro-RO', { hour: '2-digit', minute: '2-digit' });
  return `${day}, ${time}`;
}

const SENDER_LABEL = { customer: 'Client', ai_agent: 'Larisa', operator: 'Operator' } as const;

const selectClass =
  'rounded-[10px] border border-line bg-white px-3 py-2 text-[13px] text-ink outline-none focus:border-ruby';

/** Every customer chat ever, searchable. The dashboard shows only the current ones. */
export function CustomerHistory() {
  const [q, setQ] = useState('');
  const [department, setDepartment] = useState('');
  const [status, setStatus] = useState('');
  const [kind, setKind] = useState<'' | 'account' | 'anonymous'>('');
  const [days, setDays] = useState('');

  const [items, setItems] = useState<ChatListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [openId, setOpenId] = useState<string | null>(null);
  const [detail, setDetail] = useState<BackendSessionDetail | null>(null);
  const [detailError, setDetailError] = useState('');

  // The search waits a moment after typing, so the server is not asked on every key.
  useEffect(() => {
    let alive = true;
    setLoading(true);
    const filters: HistoryFilters = {
      q: q.trim(),
      department,
      status,
      kind: kind || undefined,
      days: days ? Number(days) : undefined,
    };
    const timer = window.setTimeout(() => {
      operatorHistory(filters)
        .then((rows) => {
          if (!alive) return;
          setItems(rows);
          setError('');
        })
        .catch(() => {
          if (alive) setError('Nu am putut încărca istoricul. Verifică conexiunea cu serverul.');
        })
        .finally(() => {
          if (alive) setLoading(false);
        });
    }, 250);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [q, department, status, kind, days]);

  useEffect(() => {
    if (!openId) {
      setDetail(null);
      return undefined;
    }
    let alive = true;
    setDetail(null);
    setDetailError('');
    operatorGetSession(openId)
      .then((d) => {
        if (alive) setDetail(d);
      })
      .catch(() => {
        if (alive) setDetailError('Nu am putut deschide conversația.');
      });
    return () => {
      alive = false;
    };
  }, [openId]);

  const filtersActive = Boolean(q || department || status || kind || days);
  const clearFilters = () => {
    setQ('');
    setDepartment('');
    setStatus('');
    setKind('');
    setDays('');
  };

  return (
    <div>
      <h1 className="f-head text-[28px] font-bold text-ink">Istoric conversații clienți</h1>
      <p className="mt-1 text-[13.5px] text-muted">
        Toate conversațiile păstrate. Pe Dashboard apar doar cele din ultima oră.
      </p>

      <div className="mt-5 flex flex-wrap items-center gap-2.5">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Caută după nume client, subiect sau cuvinte din conversație"
          aria-label="Caută în istoric"
          className="min-w-[260px] flex-1 rounded-[10px] border border-line bg-white px-3.5 py-2 text-[13.5px] text-ink outline-none focus:border-ruby"
        />
        <select
          value={department}
          onChange={(e) => setDepartment(e.target.value)}
          className={selectClass}
          aria-label="Subiect"
        >
          <option value="">Toate subiectele</option>
          {Object.entries(DEPARTMENT_NAMES).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className={selectClass}
          aria-label="Stare"
        >
          <option value="">Orice stare</option>
          <option value="active">Active</option>
          <option value="escalated">Escaladate</option>
          <option value="resolved">Rezolvate</option>
        </select>
        <select
          value={kind}
          onChange={(e) => setKind(e.target.value as '' | 'account' | 'anonymous')}
          className={selectClass}
          aria-label="Tip client"
        >
          <option value="">Toți clienții</option>
          <option value="account">Cu cont</option>
          <option value="anonymous">Fără cont</option>
        </select>
        <select
          value={days}
          onChange={(e) => setDays(e.target.value)}
          className={selectClass}
          aria-label="Perioadă"
        >
          <option value="">Toată perioada</option>
          <option value="1">Ultimele 24 de ore</option>
          <option value="7">Ultimele 7 zile</option>
          <option value="30">Ultimele 30 de zile</option>
        </select>
        {filtersActive && (
          <button
            type="button"
            onClick={clearFilters}
            className="rounded-full border border-ruby/40 bg-[#FDF1F3] px-3 py-1.5 text-[12.5px] font-semibold text-ruby"
          >
            Șterge filtrele ×
          </button>
        )}
      </div>

      <div className="mt-3 text-[12.5px] text-muted" role="status" aria-live="polite">
        {error || (loading ? 'Se încarcă…' : `${items.length} conversații`)}
      </div>

      <div className="mt-3 grid grid-cols-1 gap-5 xl:grid-cols-[1.15fr_1fr]">
        <div className="overflow-hidden rounded-[18px] border border-line bg-white">
          {!loading && !error && items.length === 0 ? (
            <div className="px-6 py-14 text-center text-[14px] text-muted">
              {filtersActive
                ? 'Nicio conversație nu se potrivește cu filtrele.'
                : 'Nu există încă nicio conversație cu clienții.'}
            </div>
          ) : (
            <ul className="max-h-[68vh] divide-y divide-line overflow-y-auto">
              {items.map((c) => {
                const selected = c.id === openId;
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => setOpenId(c.id)}
                      aria-current={selected}
                      className={`block w-full px-5 py-3.5 text-left transition hover:bg-warm ${
                        selected ? 'bg-[#FDF1F3]' : ''
                      }`}
                    >
                      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                        <span className="text-[14px] font-semibold text-ink">
                          {c.customer_alias}
                          {c.has_account && c.topic ? ` · ${c.topic}` : ''}
                        </span>
                        {c.has_account && (
                          <span className="rounded-full bg-ink px-2 py-0.5 text-[10.5px] font-semibold text-white">
                            Cont
                          </span>
                        )}
                        {c.fraud_flag && (
                          <span className="rounded-full bg-ruby px-2 py-0.5 text-[10.5px] font-semibold text-white">
                            Fraudă
                          </span>
                        )}
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${STATUS_TONE[c.status]}`}
                        >
                          {STATUS_LABEL[c.status]}
                        </span>
                        <span className="ml-auto text-[12px] text-muted">{formatWhen(c.updated_at)}</span>
                      </div>
                      <div className="mt-1 truncate text-[13px] text-muted">
                        {c.topic && !c.has_account ? `${c.topic} · ` : ''}
                        {c.preview || '—'}
                      </div>
                      <div className="mt-0.5 text-[11.5px] text-muted">
                        {DEPARTMENT_NAMES[c.department ?? ''] ?? 'Fără subiect'} · {c.message_count} mesaje
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="rounded-[18px] border border-line bg-white p-5 xl:sticky xl:top-5 xl:self-start">
          {!openId ? (
            <div className="py-12 text-center text-[14px] text-muted">
              Alege o conversație din listă ca să o citești.
            </div>
          ) : detailError ? (
            <div className="py-12 text-center text-[14px] text-ruby">{detailError}</div>
          ) : !detail ? (
            <div className="py-12 text-center text-[14px] text-muted">Se încarcă…</div>
          ) : (
            <div>
              <div className="f-head text-[17px] font-bold text-ink">
                {detail.customer_alias}
                {detail.has_account && detail.topic ? ` · ${detail.topic}` : ''}
              </div>
              <div className="mt-0.5 text-[12px] text-muted">
                {formatWhen(detail.created_at)} · {detail.messages.length} mesaje · doar citire
              </div>
              <div className="scroll-thin mt-4 max-h-[58vh] space-y-3 overflow-y-auto pr-1">
                {detail.messages.map((m) => {
                  const mine = m.sender === 'customer';
                  return (
                    <div key={m.id} className={mine ? 'text-right' : 'text-left'}>
                      <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">
                        {SENDER_LABEL[m.sender]}
                        {m.input_type === 'voice' ? ' · voce' : ''}
                      </div>
                      <div
                        className={`mt-1 inline-block max-w-[92%] whitespace-pre-wrap rounded-2xl px-3.5 py-2 text-left text-[13.5px] ${
                          mine ? 'bg-ink text-white' : 'bg-warm text-ink'
                        }`}
                      >
                        {m.edited_text ?? m.raw_text}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
