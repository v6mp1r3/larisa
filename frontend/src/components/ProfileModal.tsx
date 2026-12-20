import { useEffect, useState, type FormEvent } from 'react';
import { bank, type CustomerAccount, type CustomerProfile, type ProfileDetails } from '../services/larisaBackend';
import { IClose } from './Icons';
import { useSmsConfirm } from './SmsConfirm';

interface ProfileModalProps {
  onClose: () => void;
  onUpdated: (account: CustomerAccount) => void;
  onDone: (message: string) => void;
}

type Tab = 'personal' | 'contact' | 'security';
const TABS: ReadonlyArray<[Tab, string]> = [
  ['personal', 'Date personale'],
  ['contact', 'Contact'],
  ['security', 'Securitate'],
];

const field = 'w-full rounded-xl border border-line bg-white px-4 py-2.5 text-[15px] outline-none focus:border-ruby disabled:bg-warm disabled:text-muted';
const label = 'block text-sm font-semibold';

function toDetails(p: CustomerProfile): ProfileDetails {
  return {
    name: p.name, birth_date: p.birth_date, citizenship: p.citizenship, id_doc: p.id_doc, city: p.city, street: p.street,
    postal_code: p.postal_code, employment_status: p.employment_status, employer: p.employer, position: p.position,
    lang: p.lang, notify_sms: p.notify_sms, notify_email: p.notify_email,
  };
}

export function ProfileModal({ onClose, onUpdated, onDone }: ProfileModalProps) {
  const [tab, setTab] = useState<Tab>('personal');
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  const [form, setForm] = useState<ProfileDetails | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { confirm, dialog } = useSmsConfirm();

  const [firstPhone, setFirstPhone] = useState('');
  const [firstIdnp, setFirstIdnp] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [emailPw, setEmailPw] = useState('');
  const [pwCurrent, setPwCurrent] = useState('');
  const [pwNew, setPwNew] = useState('');
  const [pwRepeat, setPwRepeat] = useState('');

  const apply = (p: CustomerProfile) => {
    setProfile(p);
    setForm(toDetails(p));
    onUpdated({ id: '', name: p.name, email: p.email });
  };

  useEffect(() => {
    bank.profile().then((p) => { setProfile(p); setForm(toDetails(p)); }).catch((e: Error) => setError(e.message));
  }, []);

  const run = async (action: () => Promise<string | void>) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const message = await action();
      if (message) {
        setSaved(message);
        onDone(message);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Nu am putut salva.');
    }
    setBusy(false);
  };

  const set = <K extends keyof ProfileDetails>(key: K, value: ProfileDetails[K]) => form && setForm({ ...form, [key]: value });
  const txt = (key: 'birth_date' | 'id_doc' | 'city' | 'street' | 'postal_code' | 'employer' | 'position') => ({
    value: form?.[key] ?? '',
    onChange: (e: { target: { value: string } }) => set(key, e.target.value || null),
  });

  const save = (e: FormEvent) => {
    e.preventDefault();
    if (!form) return;
    void run(async () => {
      apply(await bank.updateProfile(form));
      return 'Datele au fost salvate.';
    });
  };

  const saveButton = (
    <button type="submit" className="btn btn-ruby w-full" disabled={busy}>
      Salvează
    </button>
  );

  return (
    <>
      <div className="fixed inset-0 z-[70] grid place-items-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-label="Datele mele" onClick={onClose}>
        <div className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="f-head text-xl font-bold">Datele mele</h2>
            <button type="button" onClick={onClose} aria-label="Închide">
              <IClose size={18} />
            </button>
          </div>

          {profile && !profile.complete && (
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                void run(async () => {
                  await bank.saveProfile(firstPhone, firstIdnp);
                  apply(await bank.profile());
                  return 'Datele de bază au fost salvate.';
                });
              }}
            >
              <input className={field} placeholder="Telefon" value={firstPhone} onChange={(e) => setFirstPhone(e.target.value)} required pattern="\+?\d{8,15}" />
              <input className={field} placeholder="IDNP inventat (13 cifre)" value={firstIdnp} onChange={(e) => setFirstIdnp(e.target.value)} required pattern="\d{13}" inputMode="numeric" />
              <button type="submit" className="btn btn-ruby w-full" disabled={busy}>
                Continuă
              </button>
            </form>
          )}

          {profile?.complete && form && (
            <>
              <div className="mb-4 flex gap-1">
                {TABS.map(([id, text]) => (
                  <button key={id} type="button" className={`navbtn ${tab === id ? 'font-bold underline' : ''}`} onClick={() => { setTab(id); setError(null); setSaved(null); }}>
                    {text}
                  </button>
                ))}
              </div>

              {tab === 'personal' && (
                <form className="space-y-3" onSubmit={save}>
                  <label className={label}>
                    Nume complet
                    <input className={`${field} mt-1`} value={form.name} onChange={(e) => set('name', e.target.value)} required minLength={2} maxLength={80} autoComplete="name" />
                  </label>
                  <div className="grid grid-cols-2 gap-3">
                    <label className={label}>
                      Data nașterii
                      <input type="date" className={`${field} mt-1`} max={new Date().toISOString().slice(0, 10)} {...txt('birth_date')} />
                    </label>
                    <label className={label}>
                      Cetățenie
                      <select className={`${field} mt-1`} value={form.citizenship ?? ''} onChange={(e) => set('citizenship', e.target.value || null)}>
                        <option value="">–</option>
                        {['Republica Moldova', 'România', 'Ucraina', 'Altă'].map((c) => (
                          <option key={c}>{c}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <label className={label}>
                      IDNP
                      <input className={`${field} mt-1`} value={profile.idnp ?? ''} disabled />
                    </label>
                    <label className={label}>
                      Act de identitate
                      <input className={`${field} mt-1`} placeholder="A12345678" pattern="[A-Z]{1,2}\d{7,8}" {...txt('id_doc')} onChange={(e) => set('id_doc', e.target.value.toUpperCase() || null)} />
                    </label>
                  </div>
                  <label className={label}>
                    Situația ta
                    <select className={`${field} mt-1`} value={form.employment_status ?? ''} onChange={(e) => set('employment_status', e.target.value || null)}>
                      <option value="">–</option>
                      <option value="salariat">Salariat</option>
                      <option value="pensionar">Pensionar</option>
                      <option value="antreprenor">Antreprenor</option>
                      <option value="student">Student</option>
                      <option value="fara_venit">Fără venit</option>
                    </select>
                  </label>
                  <div className="grid grid-cols-2 gap-3">
                    <label className={label}>
                      Angajator
                      <input className={`${field} mt-1`} maxLength={80} {...txt('employer')} />
                    </label>
                    <label className={label}>
                      Funcția
                      <input className={`${field} mt-1`} maxLength={60} {...txt('position')} />
                    </label>
                  </div>
                  {saveButton}
                </form>
              )}

              {tab === 'contact' && (
                <div className="space-y-4">
                  <form
                    className="space-y-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void run(async () => {
                        const p = await confirm('profile_phone', { phone: newPhone }, `Schimbi numărul de telefon în ${newPhone}.`, (otp) => bank.changePhone(newPhone, otp));
                        if (p) {
                          apply(p);
                          setNewPhone('');
                          return 'Numărul de telefon a fost schimbat.';
                        }
                      });
                    }}
                  >
                    <label className={label}>
                      Telefon <span className="font-normal text-muted">{profile.phone}</span>
                      <input className={`${field} mt-1`} placeholder="Număr nou, ex. +37360000000" value={newPhone} onChange={(e) => setNewPhone(e.target.value)} pattern="\+?\d{8,15}" />
                    </label>
                    <button type="submit" className="navbtn font-bold" disabled={busy || !newPhone}>
                      Schimbă telefonul (cod SMS)
                    </button>
                  </form>

                  <form
                    className="space-y-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void run(async () => {
                        apply(await bank.changeEmail(newEmail, emailPw));
                        setNewEmail('');
                        setEmailPw('');
                        return 'Emailul a fost schimbat.';
                      });
                    }}
                  >
                    <label className={label}>
                      Email <span className="font-normal text-muted">{profile.email}</span>
                      <input type="email" className={`${field} mt-1`} placeholder="Email nou" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} autoComplete="off" />
                    </label>
                    {newEmail && <input type="password" className={field} placeholder="Parola ta, pentru confirmare" value={emailPw} onChange={(e) => setEmailPw(e.target.value)} autoComplete="current-password" required />}
                    <button type="submit" className="navbtn font-bold" disabled={busy || !newEmail || !emailPw}>
                      Schimbă emailul
                    </button>
                  </form>

                  <form className="space-y-3 border-t border-line pt-3" onSubmit={save}>
                    <label className={label}>
                      Localitate
                      <input className={`${field} mt-1`} maxLength={60} autoComplete="address-level2" {...txt('city')} />
                    </label>
                    <div className="grid grid-cols-[1fr_7rem] gap-3">
                      <label className={label}>
                        Strada, nr.
                        <input className={`${field} mt-1`} maxLength={80} autoComplete="street-address" {...txt('street')} />
                      </label>
                      <label className={label}>
                        Cod poștal
                        <input className={`${field} mt-1`} placeholder="MD-2001" pattern="(MD-?)?\d{4}" autoComplete="postal-code" {...txt('postal_code')} />
                      </label>
                    </div>
                    <div className="flex gap-3">
                      <label className={`${label} flex-1`}>
                        Limba
                        <select className={`${field} mt-1`} value={form.lang} onChange={(e) => set('lang', e.target.value as 'ro' | 'ru')}>
                          <option value="ro">Română</option>
                          <option value="ru">Русский</option>
                        </select>
                      </label>
                      <div className="flex flex-1 flex-col justify-end gap-1 pb-2 text-sm">
                        <label className="flex items-center gap-2">
                          <input type="checkbox" className="accent-[#a6102b]" checked={form.notify_sms} onChange={(e) => set('notify_sms', e.target.checked)} /> Notificări SMS
                        </label>
                        <label className="flex items-center gap-2">
                          <input type="checkbox" className="accent-[#a6102b]" checked={form.notify_email} onChange={(e) => set('notify_email', e.target.checked)} /> Notificări email
                        </label>
                      </div>
                    </div>
                    {saveButton}
                  </form>
                </div>
              )}

              {tab === 'security' && (
                <form
                  className="space-y-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (pwNew !== pwRepeat) {
                      setError('Parolele noi nu coincid.');
                      return;
                    }
                    void run(async () => {
                      await bank.changePassword(pwCurrent, pwNew);
                      setPwCurrent('');
                      setPwNew('');
                      setPwRepeat('');
                      return 'Parola a fost schimbată.';
                    });
                  }}
                >
                  <input type="password" className={field} placeholder="Parola actuală" value={pwCurrent} onChange={(e) => setPwCurrent(e.target.value)} autoComplete="current-password" required />
                  <input type="password" className={field} placeholder="Parola nouă, min. 8 caractere" value={pwNew} onChange={(e) => setPwNew(e.target.value)} autoComplete="new-password" required minLength={8} />
                  <input type="password" className={field} placeholder="Repetă parola nouă" value={pwRepeat} onChange={(e) => setPwRepeat(e.target.value)} autoComplete="new-password" required minLength={8} />
                  <button type="submit" className="btn btn-ruby w-full" disabled={busy}>
                    Schimbă parola
                  </button>
                </form>
              )}
            </>
          )}

          {saved && (
            <p role="status" className="mt-3 text-sm font-semibold text-green-700">
              {saved}
            </p>
          )}
          {error && (
            <p role="alert" className="mt-3 text-sm font-semibold text-ruby">
              {error}
            </p>
          )}
        </div>
      </div>
      {dialog}
    </>
  );
}
