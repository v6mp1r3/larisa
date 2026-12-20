import { useCallback, useEffect, useState } from 'react';
import {
  bank,
  type BankCard,
  type BankCredit,
  type BankDeposit,
  type BankOverview,
  type EarlyQuote,
  type ScheduleRow,
} from '../services/larisaBackend';
import { AcceptTerms } from './AcceptTerms';
import { ContractModal, StatementModal } from './Documents';
import { IClose } from './Icons';
import { Slider } from './Slider';
import { useSmsConfirm } from './SmsConfirm';

export type PanelTab = 'account' | 'cards' | 'credits' | 'deposits';

interface AccountPanelProps {
  initialTab: PanelTab;
  onClose: () => void;
  onDone: (message: string) => void;
}

const mdl = (n: number, cur = 'MDL') => `${n.toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${cur}`;
const day = (iso: string) => new Date(iso).toLocaleDateString('ro-RO');

const CARD_STATUS: Record<BankCard['status'], string> = {
  preparing: 'în producție',
  ready: 'gata, activează-l',
  active: 'activ',
  blocked: 'blocat',
};

const CREDIT_STATUS: Record<BankCredit['status'], string> = {
  in_review: 'în analiză',
  approved: 'aprobat',
  rejected: 'respins',
  declined: 'refuzat',
  active: 'activ',
  closed: 'închis',
};

const DEPOSIT_STATUS: Record<BankDeposit['status'], string> = { active: 'activ', matured: 'la scadență', closed: 'retras' };

const TABS: ReadonlyArray<[PanelTab, string]> = [
  ['account', 'Cont'],
  ['cards', 'Carduri'],
  ['credits', 'Credite'],
  ['deposits', 'Depozite'],
];

const small = 'btn btn-ruby !px-4 !py-2 !text-[13px]';
const ghost = 'navbtn font-bold';
const input = 'rounded-lg border border-line px-2 py-1 text-sm';

type Doc = { kind: 'credit' | 'card' | 'deposit'; id: string } | 'statement' | null;

export function AccountPanel({ initialTab, onClose, onDone }: AccountPanelProps) {
  const [tab, setTab] = useState<PanelTab>(initialTab);
  const [data, setData] = useState<BankOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cash, setCash] = useState(5000);
  const [pins, setPins] = useState<Record<string, string>>({});
  const [schedule, setSchedule] = useState<{ id: string; rows: ScheduleRow[] } | null>(null);
  const [quote, setQuote] = useState<{ id: string; q: EarlyQuote } | null>(null);
  const [agreed, setAgreed] = useState<Record<string, boolean>>({});
  const [doc, setDoc] = useState<Doc>(null);
  const { confirm, dialog } = useSmsConfirm();

  const reload = useCallback(async () => {
    try {
      setData(await bank.overview());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Nu am putut încărca contul.');
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const waiting = data?.credits.some((c) => c.status === 'in_review') || data?.cards.some((c) => c.status === 'preparing');
  useEffect(() => {
    if (!waiting) return undefined;
    const t = window.setInterval(() => void reload(), 4000);
    return () => window.clearInterval(t);
  }, [waiting, reload]);

  const run = async (action: () => Promise<string | void>, then?: () => void) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const message = await action();
      await reload();
      if (message) onDone(message);
      then?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Operațiunea nu a reușit.');
    }
    setBusy(false);
  };

  const show = (t: PanelTab) => {
    setTab(t);
    setError(null);
    setQuote(null);
  };

  const credits = data?.credits.filter((c) => c.status !== 'declined') ?? [];

  return (
    <>
      <div className="fixed inset-0 z-[70] grid place-items-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label="Contul meu" onClick={onClose}>
        <div className="max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="f-head text-xl font-bold">
              Contul meu <span className="text-xs font-normal text-muted">demo · bani fictivi</span>
            </h2>
            <button type="button" onClick={onClose} aria-label="Închide">
              <IClose size={18} />
            </button>
          </div>

          <div className="mb-4 flex flex-wrap gap-1">
            {TABS.map(([id, label]) => (
              <button key={id} type="button" className={`navbtn ${tab === id ? 'font-bold underline' : ''}`} onClick={() => show(id)}>
                {label}
              </button>
            ))}
          </div>

          {tab === 'account' && data && (
            <div className="space-y-4">
              <section className="rounded-xl bg-ink p-4 text-white">
                <div className="text-xs uppercase tracking-wider opacity-70">Cont curent</div>
                <div className="f-head text-3xl font-bold">{mdl(data.account.balance)}</div>
                <div className="mt-1 text-xs opacity-80">{data.account.iban}</div>
                <div className="mt-2 flex flex-wrap gap-x-4 text-sm opacity-90">
                  {data.wallets.map((w) => (
                    <span key={w.currency}>
                      {w.currency} <b>{w.balance.toLocaleString('ro-RO', { minimumFractionDigits: 2 })}</b>
                    </span>
                  ))}
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <input type="number" className="w-28 rounded-lg px-2 py-1 text-sm text-ink" min={100} max={100000} step={100} value={cash} onChange={(e) => setCash(Number(e.target.value))} aria-label="Suma de depus" />
                  <button type="button" className="btn btn-line !px-3 !py-1 !text-[13px]" disabled={busy} onClick={() => void run(() => bank.deposit(cash).then(() => `${mdl(cash)} depuși în cont.`))}>
                    Depune numerar
                  </button>
                  <button type="button" className="btn btn-line !px-3 !py-1 !text-[13px]" onClick={() => setDoc('statement')}>
                    Extras de cont
                  </button>
                </div>
              </section>
              <ul className="divide-y divide-line text-sm">
                {data.transactions.length === 0 && <li className="py-2 text-muted">Nicio operațiune.</li>}
                {data.transactions.map((t, i) => (
                  <li key={i} className="flex items-start justify-between gap-3 py-2">
                    <span>
                      {t.description}
                      <span className="block text-xs text-muted">{day(t.created_at)}</span>
                    </span>
                    <span className={`whitespace-nowrap font-semibold ${t.amount < 0 ? 'text-ruby' : ''}`}>
                      {t.amount > 0 ? '+' : ''}
                      {mdl(t.amount, t.currency)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {tab === 'cards' && data && (
            <ul className="space-y-2">
              {data.cards.length === 0 && <li className="text-sm text-muted">Niciun card.</li>}
              {data.cards.map((c) => (
                <li key={c.id} className="rounded-xl border border-line px-4 py-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <b>{c.name}</b>
                    <span className="text-xs text-muted">{CARD_STATUS[c.status]}</span>
                  </div>
                  <div className="mt-1 font-mono tracking-wider">{c.number}</div>
                  <div className="text-muted">
                    {c.holder} · exp. {c.expires}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    <button type="button" className={ghost} onClick={() => setDoc({ kind: 'card', id: c.id })}>
                      Convenție
                    </button>
                    {c.status === 'active' && (
                      <button type="button" className={ghost} disabled={busy} onClick={() => void run(() => bank.blockCard(c.id).then(() => `Cardul •••• ${c.number.slice(-4)} a fost blocat.`))}>
                        Blochează
                      </button>
                    )}
                    {c.status === 'blocked' && (
                      <button type="button" className={ghost} disabled={busy} onClick={() => void run(() => bank.unblockCard(c.id).then(() => `Cardul •••• ${c.number.slice(-4)} a fost deblocat.`))}>
                        Deblochează
                      </button>
                    )}
                  </div>
                  {c.status === 'ready' && (
                    <div className="mt-2 flex items-center gap-2">
                      <input className={`${input} w-28`} placeholder="PIN, 4 cifre" inputMode="numeric" maxLength={4} value={pins[c.id] ?? ''} onChange={(e) => setPins({ ...pins, [c.id]: e.target.value.replace(/\D/g, '') })} />
                      <button
                        type="button"
                        className={small}
                        disabled={busy || (pins[c.id] ?? '').length !== 4}
                        onClick={() =>
                          void run(async () => {
                            const ok = await confirm('card_activate', { card_id: c.id }, `Activezi cardul •••• ${c.number.slice(-4)} cu PIN nou.`, (otp) => bank.activateCard(c.id, pins[c.id], otp));
                            if (ok !== undefined) return `Cardul ${c.number.slice(-4)} este activ.`;
                          })
                        }
                      >
                        Activează
                      </button>
                    </div>
                  )}
                  {(c.status === 'active' || c.status === 'blocked') && (
                    <CardControls card={c} merchants={data.limits.merchants} busy={busy} run={run} confirm={confirm} />
                  )}
                </li>
              ))}
            </ul>
          )}

          {tab === 'credits' && data && (
            <div className="space-y-3">
              {credits.length === 0 && <p className="text-sm text-muted">Niciun credit.</p>}
              {credits.map((c) => (
                <div key={c.id} className="rounded-xl border border-line px-4 py-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <b>
                      {mdl(c.amount)} · {c.months} luni
                    </b>
                    <span className="text-xs text-muted">{CREDIT_STATUS[c.status]}</span>
                  </div>
                  <div className="text-muted">{c.reason}</div>
                  {(c.status === 'approved' || c.status === 'active' || c.status === 'in_review') && (
                    <div className="mt-1 text-muted">
                      {c.rate}% · DAE {c.apr}% · rată {mdl(c.monthly_payment)} · comision {mdl(c.fee)}
                    </div>
                  )}
                  {c.status === 'approved' && (
                    <div className="mt-2 space-y-2">
                      <AcceptTerms checked={!!agreed[c.id]} onChange={(v) => setAgreed({ ...agreed, [c.id]: v })} label="Am citit și accept condițiile creditului." onView={() => setDoc({ kind: 'credit', id: c.id })} />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          className={small}
                          disabled={busy || !agreed[c.id]}
                          onClick={() =>
                            void run(async () => {
                              const ok = await confirm('credit_accept', { credit_id: c.id }, `Accepți creditul de ${mdl(c.amount)} pe ${c.months} luni.`, (otp) => bank.acceptCredit(c.id, otp));
                              if (ok !== undefined) return `${mdl(c.amount)} virați în cont.`;
                            })
                          }
                        >
                          Acceptă oferta
                        </button>
                        <button type="button" className="navbtn" disabled={busy} onClick={() => void run(() => bank.declineCredit(c.id).then(() => 'Ai refuzat oferta.'))}>
                          Refuz
                        </button>
                      </div>
                    </div>
                  )}
                  {c.status === 'active' && (
                    <div className="mt-1">
                      <div>
                        Rest: <b>{mdl(c.remaining_principal ?? 0)}</b> · rate {c.paid_installments}/{c.months}
                        {c.next_due && <> · scadență {day(c.next_due)}</>}
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        <button type="button" className={ghost} disabled={busy} onClick={() => void run(() => bank.payInstallment(c.id).then(() => `Rata ${c.paid_installments + 1}/${c.months} plătită.`))}>
                          Plătește rata
                        </button>
                        <button type="button" className={ghost} disabled={busy} onClick={() => void bank.schedule(c.id).then((rows) => setSchedule(schedule?.id === c.id ? null : { id: c.id, rows })).catch((e: Error) => setError(e.message))}>
                          Grafic
                        </button>
                        <button type="button" className={ghost} onClick={() => setDoc({ kind: 'credit', id: c.id })}>
                          Contract
                        </button>
                        <button type="button" className={ghost} disabled={busy} onClick={() => void bank.earlyQuote(c.id).then((q) => setQuote({ id: c.id, q })).catch((e: Error) => setError(e.message))}>
                          Închide credit
                        </button>
                      </div>
                    </div>
                  )}
                  {c.status === 'closed' && (
                    <button type="button" className={ghost} onClick={() => setDoc({ kind: 'credit', id: c.id })}>
                      Contract
                    </button>
                  )}
                  {quote?.id === c.id && (
                    <div className="mt-2 rounded-xl bg-warm p-3">
                      <div>Rest de plată: {mdl(quote.q.principal)}</div>
                      <div>
                        Comision {quote.q.fee_percent}%: {mdl(quote.q.fee)}
                      </div>
                      <div className="font-bold">Total: {mdl(quote.q.total)}</div>
                      <div className="text-xs text-muted">Sold cont: {mdl(quote.q.balance)}</div>
                      <div className="mt-2 flex gap-2">
                        <button
                          type="button"
                          className={small}
                          disabled={busy}
                          onClick={() =>
                            void run(
                              async () => {
                                const q = await confirm('credit_close', { credit_id: c.id }, `Achiți ${mdl(quote.q.total)} și închizi creditul.`, (otp) => bank.closeCredit(c.id, otp));
                                if (q) return `Credit închis: ${mdl(q.total)} achitați.`;
                              },
                              () => setQuote(null),
                            )
                          }
                        >
                          Achit {mdl(quote.q.total)}
                        </button>
                        <button type="button" className="navbtn" onClick={() => setQuote(null)}>
                          Anulează
                        </button>
                      </div>
                    </div>
                  )}
                  {schedule?.id === c.id && (
                    <div className="mt-2 max-h-56 overflow-auto rounded-xl border border-line">
                      <table className="w-full text-xs">
                        <thead className="sticky top-0 bg-warm">
                          <tr>
                            <th className="p-1 text-left">Nr</th>
                            <th className="p-1 text-left">Data</th>
                            <th className="p-1 text-right">Rată</th>
                            <th className="p-1 text-right">Dobândă</th>
                            <th className="p-1 text-right">Sold</th>
                          </tr>
                        </thead>
                        <tbody>
                          {schedule.rows.map((r) => (
                            <tr key={r.n} className={r.paid ? 'text-muted line-through' : ''}>
                              <td className="p-1">{r.n}</td>
                              <td className="p-1">{day(r.due)}</td>
                              <td className="p-1 text-right">{r.payment.toFixed(2)}</td>
                              <td className="p-1 text-right">{r.interest.toFixed(2)}</td>
                              <td className="p-1 text-right">{r.balance.toFixed(2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {tab === 'deposits' && data && (
            <ul className="space-y-2">
              {data.deposits.length === 0 && <li className="text-sm text-muted">Niciun depozit.</li>}
              {data.deposits.map((d) => (
                <li key={d.id} className="rounded-xl border border-line px-4 py-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <b>
                      {mdl(d.amount)} · {d.months} luni · {d.rate}%
                    </b>
                    <span className="text-xs text-muted">{DEPOSIT_STATUS[d.status]}</span>
                  </div>
                  <div className="text-muted">
                    Dobândă lunară {mdl(d.monthly_interest)} · luni plătite {d.paid_months}/{d.months}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {d.status === 'active' && (
                      <>
                        <button type="button" className={ghost} disabled={busy} onClick={() => void run(() => bank.depositInterest(d.id).then(() => `Dobânda de ${mdl(d.monthly_interest)} a intrat în cont.`))}>
                          Primește dobânda
                        </button>
                        <button type="button" className={ghost} disabled={busy} onClick={() => void run(() => bank.closeDeposit(d.id).then(() => `Depozitul de ${mdl(d.amount)} a fost retras.`))}>
                          Retrage depozitul
                        </button>
                      </>
                    )}
                    <button type="button" className={ghost} onClick={() => setDoc({ kind: 'deposit', id: d.id })}>
                      Contract
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {error && (
            <p role="alert" className="mt-3 text-sm font-semibold text-ruby">
              {error}
            </p>
          )}
        </div>
      </div>
      {doc === 'statement' && <StatementModal onClose={() => setDoc(null)} />}
      {doc && doc !== 'statement' && <ContractModal kind={doc.kind} id={doc.id} onClose={() => setDoc(null)} />}
      {dialog}
    </>
  );
}

interface CardControlsProps {
  card: BankCard;
  merchants: string[];
  busy: boolean;
  run: (action: () => Promise<string | void>, then?: () => void) => Promise<void>;
  confirm: ReturnType<typeof useSmsConfirm>['confirm'];
}

function CardControls({ card, merchants, busy, run, confirm }: CardControlsProps) {
  const [limit, setLimit] = useState(card.daily_limit);
  const [merchant, setMerchant] = useState(merchants[0]);
  const [amount, setAmount] = useState(150);
  const last4 = card.number.slice(-4);
  const usedPct = Math.min(100, (card.spent_today / card.daily_limit) * 100);

  const saveLimit = () =>
    run(async () => {
      if (limit > card.daily_limit) {
        const ok = await confirm('card_limit', { card_id: card.id, daily_limit: limit }, `Limita zilnică a cardului •••• ${last4} crește la ${limit.toLocaleString('ro-RO')} MDL.`, (otp) =>
          bank.cardControls(card.id, { daily_limit: limit, otp }),
        );
        if (ok === undefined) return;
      } else {
        await bank.cardControls(card.id, { daily_limit: limit });
      }
      return `Limita zilnică: ${limit.toLocaleString('ro-RO')} MDL.`;
    });

  const pay = (channel: 'pos' | 'online' | 'atm') =>
    run(async () => {
      const r = await bank.cardPay(card.id, channel, merchant, amount);
      return channel === 'atm' ? `Ai retras ${amount} MDL la bancomat.` : `Plată de ${amount} MDL (${r.spent_today.toLocaleString('ro-RO')} din ${r.daily_limit.toLocaleString('ro-RO')} MDL azi).`;
    });

  return (
    <details className="mt-2 rounded-xl bg-warm px-3 py-2">
      <summary className="cursor-pointer font-semibold">Limite și plăți</summary>
      <div className="mt-2 space-y-3">
        <div>
          <div className="flex justify-between text-xs text-muted">
            <span>Folosit azi {card.spent_today.toLocaleString('ro-RO')} MDL</span>
            <span>Limită {card.daily_limit.toLocaleString('ro-RO')} MDL</span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-line">
            <div className="h-1.5 rounded-full bg-ruby" style={{ width: `${usedPct}%` }} />
          </div>
        </div>
        <Slider label={`Limită zilnică: ${limit.toLocaleString('ro-RO')} MDL`} value={limit} min={500} max={card.max_limit} step={500} onChange={setLimit} />
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-1">
            <input type="checkbox" className="accent-[#a6102b]" checked={card.online_enabled} disabled={busy} onChange={(e) => void run(() => bank.cardControls(card.id, { online: e.target.checked }).then(() => (e.target.checked ? 'Plăți online activate.' : 'Plăți online oprite.')))} />
            Plăți online
          </label>
          <label className="flex items-center gap-1">
            <input type="checkbox" className="accent-[#a6102b]" checked={card.atm_enabled} disabled={busy} onChange={(e) => void run(() => bank.cardControls(card.id, { atm: e.target.checked }).then(() => (e.target.checked ? 'Bancomat activat.' : 'Bancomat oprit.')))} />
            Bancomat
          </label>
          <button type="button" className={small} disabled={busy || limit === card.daily_limit} onClick={() => void saveLimit()}>
            Salvează limita
          </button>
        </div>
        <div className="border-t border-line pt-2">
          <div className="mb-1 text-xs font-bold uppercase tracking-wider text-muted">Plată de test</div>
          <div className="flex flex-wrap items-center gap-2">
            <select className={input} value={merchant} onChange={(e) => setMerchant(e.target.value)} aria-label="Comerciant">
              {merchants.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
            <input type="number" className={`${input} w-24`} min={1} value={amount} onChange={(e) => setAmount(Number(e.target.value))} aria-label="Suma" />
          </div>
          <div className="mt-2 flex flex-wrap gap-1">
            <button type="button" className={ghost} disabled={busy || card.status !== 'active'} onClick={() => void pay('pos')}>
              La POS
            </button>
            <button type="button" className={ghost} disabled={busy || card.status !== 'active'} onClick={() => void pay('online')}>
              Online
            </button>
            <button type="button" className={ghost} disabled={busy || card.status !== 'active'} onClick={() => void pay('atm')}>
              Bancomat
            </button>
          </div>
        </div>
      </div>
    </details>
  );
}
