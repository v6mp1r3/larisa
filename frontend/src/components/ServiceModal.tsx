import { useEffect, useState } from 'react';
import { bank, type BankCard, type BankCredit, type BankOverview, type CreditApplication } from '../services/larisaBackend';
import { IClose } from './Icons';
import { Slider } from './Slider';

export type Service = 'card_open' | 'credit_open' | 'deposit_open' | 'payment';

interface ServiceModalProps {
  service: Service;
  onClose: () => void;
  onDone: (message: string) => void;
  onOpenAccount: () => void;
}

const mdl = (n: number) => `${n.toLocaleString('ro-RO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} MDL`;
const TITLE: Record<Service, string> = {
  card_open: 'Card nou',
  credit_open: 'Cerere de credit',
  deposit_open: 'Depozit Tezaur',
  payment: 'Trimite bani',
};
const field = 'w-full rounded-xl border border-line bg-white px-4 py-3 text-[15px] outline-none focus:border-ruby';
const DEPOSIT_RATES: Record<number, number> = { 3: 5.5, 6: 6.5, 12: 7.25 };

export function ServiceModal({ service, onClose, onDone, onOpenAccount }: ServiceModalProps) {
  const [data, setData] = useState<BankOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BankCredit | null>(null);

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

  const load = async () => {
    try {
      const o = await bank.overview();
      setData(o);
      setBranch((b) => b || o.limits.branches[0]);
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
      if (message) onDone(message);
      if (closeAfter) onClose();
      else await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Operațiunea nu a reușit.');
    }
    setBusy(false);
  };

  const needProfile = data && !data.profile.complete;

  return (
    <div className="fixed inset-0 z-[70] grid place-items-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label={TITLE[service]} onClick={onClose}>
      <div className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="f-head text-xl font-bold">
            {TITLE[service]} <span className="text-xs font-normal text-muted">demo</span>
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
                <input type="radio" name="card" className="mt-1" checked={cardType === id} onChange={() => setCardType(id)} />
                <span className="text-sm">
                  <b>{id === 'nistru' ? 'Card Nistru' : 'Card Nistru Gold'}</b>
                  <span className="block text-muted">{id === 'nistru' ? 'Gratuit' : 'Emitere 150 MDL'}</span>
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
            <button type="button" className="btn btn-ruby w-full" disabled={busy} onClick={() => void run(() => bank.requestCard(cardType, branch).then(() => 'Cererea de card a fost trimisă.'))}>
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
            <button
              type="button"
              className="btn btn-ruby w-full"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  setResult(await bank.applyCredit(app));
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
              <div className="f-head text-lg font-bold">
                {result.status === 'approved' ? 'Aprobat' : result.status === 'in_review' ? 'În analiză' : 'Respins'}
              </div>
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
              <div className="flex gap-2">
                <button type="button" className="btn btn-ruby flex-1" disabled={busy} onClick={() => void run(() => bank.acceptCredit(result.id).then(() => `${mdl(result.amount)} virați în cont.`))}>
                  Acceptă oferta
                </button>
                <button type="button" className="navbtn" disabled={busy} onClick={() => void run(() => bank.declineCredit(result.id).then(() => 'Ai refuzat oferta.'))}>
                  Refuz
                </button>
              </div>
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
            <button type="button" className="btn btn-ruby w-full" disabled={busy} onClick={() => void run(() => bank.openDeposit(depAmount, depMonths).then(() => `Depozit de ${mdl(depAmount)} deschis pe ${depMonths} luni.`))}>
              Deschide depozitul
            </button>
          </div>
        )}

        {data && !needProfile && service === 'payment' && (
          <div className="space-y-3">
            <div className="text-sm text-muted">Sold: {mdl(data.account.balance)}</div>
            <input className={field} placeholder="IBAN destinatar (MD…)" value={iban} onChange={(e) => setIban(e.target.value)} autoComplete="off" />
            <input type="number" className={field} min={1} max={50000} value={payAmount} onChange={(e) => setPayAmount(Number(e.target.value))} aria-label="Suma" />
            <input className={field} placeholder="Detalii (opțional)" maxLength={60} value={note} onChange={(e) => setNote(e.target.value)} />
            <p className="text-xs text-muted">Între conturi Nistru: 0 MDL. Spre altă bancă: 5 MDL.</p>
            <button
              type="button"
              className="btn btn-ruby w-full"
              disabled={busy || iban.trim().length < 15}
              onClick={() => void run(() => bank.transfer(iban, payAmount, note).then((r) => `${mdl(r.amount)} trimiși${r.fee ? ` (comision ${mdl(r.fee)})` : ''}.`))}
            >
              Trimite {mdl(payAmount)}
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
  );
}
