import { useState, type FormEvent } from 'react';
import { loginCustomer, registerCustomer, type CustomerAccount } from '../services/larisaBackend';
import { IClose } from './Icons';

interface AuthModalProps {
  onClose: () => void;
  onDone: (account: CustomerAccount) => void;
}

export function AuthModal({ onClose, onDone }: AuthModalProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const account =
        mode === 'login'
          ? await loginCustomer(email.trim(), password)
          : await registerCustomer(name.trim(), email.trim(), password);
      onDone(account);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Nu am putut face autentificarea.');
    }
    setBusy(false);
  };

  const field = 'w-full rounded-xl border border-line bg-white px-4 py-3 text-[15px] outline-none focus:border-ruby';

  return (
    <div
      className="fixed inset-0 z-[70] grid place-items-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Autentificare"
      onClick={onClose}
    >
      <div className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="f-head text-xl font-bold">{mode === 'login' ? 'Autentificare' : 'Cont nou'}</h2>
          <button type="button" onClick={onClose} aria-label="Închide">
            <IClose size={18} />
          </button>
        </div>
        <p className="mb-4 text-sm text-muted">
          Un cont este necesar doar pentru acțiuni, de exemplu deschiderea unui card. Întrebările simple rămân
          deschise tuturor.
        </p>
        <form onSubmit={submit} className="space-y-3">
          {mode === 'register' && (
            <input
              className={field}
              placeholder="Nume complet"
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              minLength={2}
            />
          )}
          <input
            className={field}
            type="email"
            placeholder="Email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          <input
            className={field}
            type="password"
            placeholder={mode === 'register' ? 'Parolă (minim 8 caractere)' : 'Parolă'}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={mode === 'register' ? 8 : 1}
          />
          {error && (
            <p role="alert" className="text-sm font-semibold text-ruby">
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-ruby w-full" disabled={busy}>
            {busy ? '…' : mode === 'login' ? 'Intră în cont' : 'Creează cont'}
          </button>
        </form>
        <button
          type="button"
          className="mt-4 w-full text-center text-sm font-semibold underline"
          onClick={() => {
            setMode(mode === 'login' ? 'register' : 'login');
            setError(null);
          }}
        >
          {mode === 'login' ? 'Nu ai cont? Creează unul' : 'Ai deja cont? Autentifică-te'}
        </button>
        <p className="mt-3 text-center text-xs text-muted">Bancă fictivă pentru demo. Nu folosi date reale.</p>
      </div>
    </div>
  );
}
