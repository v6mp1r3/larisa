import { useEffect, useState } from 'react';
import {
  bank,
  FX_RATES,
  type BankCard,
  type BankCredit,
  type BankOverview,
  type BillInfo,
  type CreditApplication,
} from '../services/larisaBackend';
import { AcceptTerms } from './AcceptTerms';
import { ContractModal } from './Documents';
import { IClose } from './Icons';
import { Slider } from './Slider';
import { useSmsConfirm } from './SmsConfirm';

export type Service = 'card_open' | 'credit_open' | 'deposit_open' | 'payment' | 'bill' | 'exchange';

interface ServiceModalProps {
  service: Service;
  onClose: () => void;
  onDone: (message: string) => void;
  onOpenAccount: () => void;
}

const mdl = (n: number, cur = 'MDL') => `${n.toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${cur}`;
const TITLE: Record<Service, string> = {
  card_open: 'Card nou',
  credit_open: 'Cerere de credit',
  deposit_open: 'Depozit Tezaur',
  payment: 'Plăți',
  bill: 'Plăți',
  exchange: 'Schimb valutar',
};
const field = 'w-full rounded-xl border border-line bg-white px-4 py-3 text-[15px] outline-none focus:border-ruby';
const DEPOSIT_RATES: Record<number, number> = { 3: 5.5, 6: 6.5, 12: 7.25 };
const PROVIDERS: Record<string, string> = {
  energie: 'Electricitate Nord',
  gaz: 'Gaz Sud',
  apa: 'Apă Canal Metropol',
  internet: 'Internet Fibră',
};
const CURRENCIES = ['MDL', 'EUR', 'USD', 'RON'];

/** What the bank would give for `amount` of `sell`: it buys at the low rate and sells at the high one. */
function quoteFx(sell: string, buy: string, amount: number): number {
  if (sell === buy || amount <= 0) return 0;
  const mdl_ = sell === 'MDL' ? amount : amount * FX_RATES[sell].buy;
  return Math.round((buy === 'MDL' ? mdl_ : mdl_ / FX_RATES[buy].sell) * 100) / 100;
}

export function ServiceModal({ service, onClose, onDone, onOpenAccount }: ServiceModalProps) {
  const [data, setData] = useState<BankOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BankCredit | null>(null);
  const [agree, setAgree] = useState(false);
  const [contractId, setContractId] = useState<string | null>(null);
  const { confirm, dialog } = useSmsConfirm();

  const [mode, setMode] = useState<'transfer' | 'bill'>(service === 'bill' ? 'bill' : 'transfer');
  const [phone, setPhone] = useState('');
  const [idnp, setIdnp] = useState('');
  const [cardType, setCardType] = useState<BankCard['card_type']>('nistru');
  const [branch, setBranch] = useState('');
  const [app, setApp] = useState<CreditApplication>({ amount: 30000, months: 24, income: 8000, employment: 'salariat', obligations: 0, purpose: 'consum' });
  const [depAmount, setDepAmount] = useState(10000);
  const [depMonths, setDepMonths] = useState(12);
  const [iban, setIban] = useState('');
  const [payAmount, setPayAmount] = useState(500);
  const [note, setNote] = useState('');
  const [provider, setProvider] = useState('energie');
  const [ref, setRef] = useState('');
  const [bill, setBill] = useState<BillInfo | null>(null);
  const [sell, setSell] = useState('MDL');
  const [buy, setBuy] = useState('EUR');
  const [fxAmount, setFxAmount] = useState(2000);

  const load = async () => {
    try {
      const o = await bank.overview();
      setData(o);
      setBranch((b) => b || o.limits.branches[0]);
      const known: CreditApplication['employment'][] = ['salariat', 'pensionar', 'antreprenor', 'fara_venit'];
      const job = o.profile.employment_status as CreditApplication['employment'] | null;
      if (job && known.includes(job)) setApp((a) => ({ ...a, employment: job }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Nu am putut încărca datele.');
    }
  };
  useEffect(() => {
    void load();
  }, []);

  const run = async (action: () => Promise<string | void>, closeAfter = true) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const message = await action();
      if (message) {
        onDone(message);
        if (closeAfter) onClose();
      }
      if (!closeAfter || !message) await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Operațiunea nu a reușit.');
    }
    setBusy(false);
  };

  const needProfile = data && !data.profile.complete;
  const title = service === 'payment' || service === 'bill' ? (mode === 'bill' ? 'Plată factură' : 'Trimite bani') : TITLE[service];
  const balanceOf = (cur: string) => (cur === 'MDL' ? data?.account.balance ?? 0 : data?.wallets.find((w) => w.currency === cur)?.balance ?? 0);

  return (
    <>
      <div className="fixed inset-0 z-[70] grid place-items-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label={title} onClick={onClose}>
        <div className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="f-head text-xl font-bold">
              {title} <span className="text-xs font-normal text-muted">demo</span>
            </h2>
            <button type="button" onClick={onClose} aria-label="Închide">
              <IClose size={18} />
            </button>
          </div>

          {needProfile && (
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                void run(() => bank.saveProfile(phone, idnp).then(() => undefined), false);
              }}
            >
              <h3 className="text-sm font-bold">Datele tale</h3>
              <input className={field} placeholder="Telefon" value={phone} onChange={(e) => setPhone(e.target.value)} required pattern="\+?\d{8,15}" />
              <input className={field} placeholder="IDNP inventat (13 cifre)" value={idnp} onChange={(e) => setIdnp(e.target.value)} required pattern="\d{13}" inputMode="numeric" />
              <button type="submit" className="btn btn-ruby w-full" disabled={busy}>
                Continuă
              </button>
            </form>
          )}

          {data && !needProfile && !result && service === 'card_open' && (
            <div className="space-y-3">
              {(['nistru', 'nistru_gold'] as const).map((id) => (
                <label key={id} className="flex cursor-pointer items-start gap-3 rounded-xl border border-line px-4 py-3">
                  <input type="radio" name="card" className="mt-1 accent-[#a6102b]" checked={cardType === id} onChange={() => setCardType(id)} />
                  <span className="text-sm">
                    <b>{id === 'nistru' ? 'Card Nistru' : 'Card Nistru Gold'}</b>
                    <span className="block text-muted">{id === 'nistru' ? 'Gratuit · limită 10.000 MDL/zi' : 'Emitere 150 MDL · limită 30.000 MDL/zi'}</span>
                  </span>
                </label>
              ))}
              <label className="block text-sm font-semibold">
                Sucursala
                <select className={`${field} mt-1`} value={branch} onChange={(e) => setBranch(e.target.value)}>
                  {data.limits.branches.map((b) => (
                    <option key={b}>{b}</option>
                  ))}
                </select>
              </label>
              <AcceptTerms checked={agree} onChange={setAgree} label="Accept convenția de card și tarifele." />
              <button type="button" className="btn btn-ruby w-full" disabled={busy || !agree} onClick={() => void run(() => bank.requestCard(cardType, branch).then(() => 'Cererea de card a fost trimisă.'))}>
                Trimite cererea
              </button>
            </div>
          )}

          {data && !needProfile && !result && service === 'credit_open' && (
            <div className="space-y-3">
              <Slider label={`Suma: ${mdl(app.amount)}`} value={app.amount} min={1000} max={200000} step={1000} ends={['1.000', '200.000 MDL']} onChange={(amount) => setApp({ ...app, amount })} />
              <Slider label={`Durata: ${app.months} luni`} value={app.months} min={6} max={60} step={6} ends={['6 luni', '60 luni']} onChange={(months) => setApp({ ...app, months })} />
              <label className="block text-sm font-semibold">
                Situația ta
                <select className={`${field} mt-1`} value={app.employment} onChange={(e) => setApp({ ...app, employment: e.target.value as CreditApplication['employment'] })}>
                  <option value="salariat">Salariat</option>
                  <option value="pensionar">Pensionar</option>
                  <option value="antreprenor">Antreprenor</option>
                  <option value="fara_venit">Fără venit dovedit</option>
                </select>
              </label>
              <label className="block text-sm font-semibold">
                Venit net lunar (MDL)
                <input type="number" className={`${field} mt-1`} min={0} value={app.income} onChange={(e) => setApp({ ...app, income: Number(e.target.value) })} />
              </label>
              <label className="block text-sm font-semibold">
                Alte rate lunare (MDL)
                <input type="number" className={`${field} mt-1`} min={0} value={app.obligations} onChange={(e) => setApp({ ...app, obligations: Number(e.target.value) })} />
              </label>
              <label className="block text-sm font-semibold">
                Scop
                <select className={`${field} mt-1`} value={app.purpose} onChange={(e) => setApp({ ...app, purpose: e.target.value as CreditApplication['purpose'] })}>
                  <option value="consum">Consum</option>
                  <option value="renovare">Renovare</option>
                  <option value="auto">Mașină</option>
                  <option value="educatie">Studii</option>
                  <option value="altele">Altele</option>
                </select>
              </label>
              <AcceptTerms checked={agree} onChange={setAgree} label="Confirm că datele sunt corecte și sunt de acord cu verificarea cererii." />
              <button
                type="button"
                className="btn btn-ruby w-full"
                disabled={busy || !agree}
                onClick={() =>
                  void run(async () => {
                    setResult(await bank.applyCredit(app));
                    setAgree(false);
                  }, false)
                }
              >
                Trimite cererea
              </button>
            </div>
          )}

          {result && (
            <div className="space-y-3 text-sm">
              <div className="rounded-xl bg-warm p-4">
                <div className="f-head text-lg font-bold">{result.status === 'approved' ? 'Aprobat' : result.status === 'in_review' ? 'În analiză' : 'Respins'}</div>
                <div className="text-muted">{result.reason}</div>
                {result.status !== 'rejected' && (
                  <div className="mt-2">
                    {mdl(result.amount)} · {result.months} luni · {result.rate}% · DAE {result.apr}%
                    <div>
                      Rată {mdl(result.monthly_payment)} · comision {mdl(result.fee)}
                    </div>
                  </div>
                )}
              </div>
              {result.status === 'approved' && (
                <>
                  <AcceptTerms checked={agree} onChange={setAgree} label="Am citit și accept condițiile creditului." onView={() => setContractId(result.id)} />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className="btn btn-ruby flex-1"
                      disabled={busy || !agree}
                      onClick={() =>
                        void run(async () => {
                          const ok = await confirm('credit_accept', { credit_id: result.id }, `Accepți creditul de ${mdl(result.amount)} pe ${result.months} luni.`, (otp) => bank.acceptCredit(result.id, otp));
                          if (ok !== undefined) return `${mdl(result.amount)} virați în cont.`;
                        })
                      }
                    >
                      Acceptă oferta
                    </button>
                    <button type="button" className="navbtn" disabled={busy} onClick={() => void run(() => bank.declineCredit(result.id).then(() => 'Ai refuzat oferta.'))}>
                      Refuz
                    </button>
                  </div>
                </>
              )}
              {result.status === 'in_review' && (
                <button type="button" className="btn btn-ruby w-full" onClick={() => { onClose(); onOpenAccount(); }}>
                  Vezi răspunsul în cont
                </button>
              )}
              {result.status === 'rejected' && (
                <button type="button" className="btn btn-ruby w-full" onClick={() => setResult(null)}>
                  Modifică cererea
                </button>
              )}
            </div>
          )}

          {data && !needProfile && service === 'deposit_open' && (
            <div className="space-y-3">
              <Slider label={`Suma: ${mdl(depAmount)}`} value={depAmount} min={1000} max={200000} step={1000} ends={['1.000', '200.000 MDL']} onChange={setDepAmount} />
              <div className="flex gap-2">
                {[3, 6, 12].map((m) => (
                  <button key={m} type="button" className={`btn flex-1 !px-2 !py-2 !text-[13px] ${depMonths === m ? 'btn-ruby' : 'btn-line !border-line !text-ink'}`} onClick={() => setDepMonths(m)}>
                    {m} luni · {DEPOSIT_RATES[m]}%
                  </button>
                ))}
              </div>
              <div className="rounded-xl bg-warm px-4 py-3 text-sm">
                Dobândă lunară: <b>{mdl((depAmount * DEPOSIT_RATES[depMonths]) / 100 / 12)}</b>
                <div className="text-muted">Sold cont: {mdl(data.account.balance)}</div>
              </div>
              <AcceptTerms checked={agree} onChange={setAgree} label="Accept condițiile depozitului (retragerea anticipată oprește dobânda)." />
              <button
                type="button"
                className="btn btn-ruby w-full"
                disabled={busy || !agree}
                onClick={() =>
                  void run(async () => {
                    const ok = await confirm('deposit_open', { amount: depAmount, months: depMonths }, `Depui ${mdl(depAmount)} pe ${depMonths} luni la ${DEPOSIT_RATES[depMonths]}%.`, (otp) => bank.openDeposit(depAmount, depMonths, otp));
                    if (ok !== undefined) return `Depozit de ${mdl(depAmount)} deschis pe ${depMonths} luni.`;
                  })
                }
              >
                Deschide depozitul
              </button>
            </div>
          )}

          {data && !needProfile && (service === 'payment' || service === 'bill') && (
            <div className="space-y-3">
              <div className="flex gap-1">
                {(['transfer', 'bill'] as const).map((m) => (
                  <button key={m} type="button" className={`navbtn ${mode === m ? 'font-bold underline' : ''}`} onClick={() => { setMode(m); setError(null); }}>
                    {m === 'transfer' ? 'Transfer' : 'Facturi'}
                  </button>
                ))}
                <span className="ml-auto self-center text-xs text-muted">Sold {mdl(data.account.balance)}</span>
              </div>

              {mode === 'transfer' && (
                <>
                  <input className={field} placeholder="IBAN destinatar (MD…)" value={iban} onChange={(e) => setIban(e.target.value)} autoComplete="off" />
                  <input type="number" className={field} min={1} max={50000} value={payAmount} onChange={(e) => setPayAmount(Number(e.target.value))} aria-label="Suma" />
                  <input className={field} placeholder="Detalii (opțional)" maxLength={60} value={note} onChange={(e) => setNote(e.target.value)} />
                  <p className="text-xs text-muted">Între conturi Nistru: 0 MDL. Spre altă bancă: 5 MDL. Maxim 50.000 MDL.</p>
                  <button
                    type="button"
                    className="btn btn-ruby w-full"
                    disabled={busy || iban.trim().length < 15}
                    onClick={() =>
                      void run(async () => {
                        const clean = iban.split(/\s+/).join('').toUpperCase();
                        const r = await confirm('transfer', { iban: clean, amount: payAmount }, `Trimiți ${mdl(payAmount)} către ${clean.slice(0, 4)}…${clean.slice(-4)}.`, (otp) => bank.transfer(iban, payAmount, note, otp));
                        if (r) return `${mdl(r.amount)} trimiși${r.fee ? ` (comision ${mdl(r.fee)})` : ''}.`;
                      })
                    }
                  >
                    Trimite {mdl(payAmount)}
                  </button>
                </>
              )}

              {mode === 'bill' && (
                <>
                  <select className={field} value={provider} onChange={(e) => { setProvider(e.target.value); setBill(null); }} aria-label="Furnizor">
                    {Object.entries(PROVIDERS).map(([id, name]) => (
                      <option key={id} value={id}>
                        {name}
                      </option>
                    ))}
                  </select>
                  <input className={field} placeholder="Cod client (6–12 cifre)" inputMode="numeric" value={ref} onChange={(e) => { setRef(e.target.value.replace(/\D/g, '')); setBill(null); }} />
                  <button type="button" className="btn btn-line !border-line !text-ink w-full" disabled={busy || ref.length < 6} onClick={() => void run(async () => { setBill(await bank.billLookup(provider, ref)); }, false)}>
                    Caută factura
                  </button>
                  {bill && (
                    <div className="rounded-xl bg-warm p-4 text-sm">
                      <div className="font-bold">{bill.provider_name}</div>
                      <div className="text-muted">
                        {bill.holder} · {bill.period}
                      </div>
                      <div className="f-head mt-1 text-2xl font-bold">{mdl(bill.due)}</div>
                      {bill.paid && <div className="font-semibold text-ruby">Achitată deja.</div>}
                    </div>
                  )}
                  {bill && !bill.paid && (
                    <button
                      type="button"
                      className="btn btn-ruby w-full"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const r = await confirm('bill', { provider: bill.provider, ref: bill.ref }, `Plătești ${mdl(bill.due)} către ${bill.provider_name}.`, (otp) => bank.billPay(bill.provider, bill.ref, otp));
                          if (r) return `Factura ${r.provider_name} (${mdl(r.due)}) a fost plătită.`;
                        })
                      }
                    >
                      Plătește {mdl(bill.due)}
                    </button>
                  )}
                </>
              )}
            </div>
          )}

          {data && !needProfile && service === 'exchange' && (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <select className={field} value={sell} onChange={(e) => setSell(e.target.value)} aria-label="Dau">
                  {CURRENCIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
                <span aria-hidden="true">→</span>
                <select className={field} value={buy} onChange={(e) => setBuy(e.target.value)} aria-label="Primesc">
                  {CURRENCIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
              <input type="number" className={field} min={1} value={fxAmount} onChange={(e) => setFxAmount(Number(e.target.value))} aria-label="Suma" />
              <div className="rounded-xl bg-warm px-4 py-3 text-sm">
                Primești: <b>{sell === buy ? '–' : mdl(quoteFx(sell, buy, fxAmount), buy)}</b>
                <div className="text-muted">
                  Disponibil {mdl(balanceOf(sell), sell)} · cumpărăm la cursul de cumpărare, vindem la cel de vânzare
                </div>
              </div>
              <button
                type="button"
                className="btn btn-ruby w-full"
                disabled={busy || sell === buy || fxAmount < 1}
                onClick={() =>
                  void run(async () => {
                    const r = await confirm('exchange', { from: sell, to: buy, amount: fxAmount }, `Schimbi ${mdl(fxAmount, sell)} în ${buy}.`, (otp) => bank.exchange(sell, buy, fxAmount, otp));
                    if (r) return `Am schimbat ${mdl(r.sold, r.from)} în ${mdl(r.received, r.to)}.`;
                  })
                }
              >
                Schimbă
              </button>
            </div>
          )}

          {error && (
            <p role="alert" className="mt-3 text-sm font-semibold text-ruby">
              {error}
            </p>
          )}
        </div>
      </div>
      {contractId && <ContractModal kind="credit" id={contractId} onClose={() => setContractId(null)} />}
      {dialog}
    </>
  );
}
