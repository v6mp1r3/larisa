import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { bank, LarisaApiError, type OtpAction, type OtpChallenge, type OtpGrant } from '../services/larisaBackend';

interface Pending {
  action: OtpAction;
  params: Record<string, unknown>;
  summary: string;
  run: (otp: OtpGrant) => Promise<unknown>;
  resolve: (value: unknown) => void;
  reject: (err: unknown) => void;
}

/**
 * Money operations need a code sent by SMS. `confirm` opens the dialog, asks the bank for a code
 * bound to exactly these values, and runs `run` with the code the customer typed.
 * Resolves with the result, or undefined when the customer cancels.
 */
export function useSmsConfirm(): {
  confirm: <T>(action: OtpAction, params: Record<string, unknown>, summary: string, run: (otp: OtpGrant) => Promise<T>) => Promise<T | undefined>;
  dialog: ReactNode;
} {
  const [pending, setPending] = useState<Pending | null>(null);

  const confirm = useCallback(
    <T,>(action: OtpAction, params: Record<string, unknown>, summary: string, run: (otp: OtpGrant) => Promise<T>) =>
      new Promise<T | undefined>((resolve, reject) => {
        setPending({ action, params, summary, run, resolve: resolve as (v: unknown) => void, reject });
      }),
    [],
  );

  const dialog = pending
    ? createPortal(<SmsDialog key={pending.summary + pending.action} pending={pending} onClose={() => setPending(null)} />, document.body)
    : null;
  return { confirm, dialog };
}

function SmsDialog({ pending, onClose }: { pending: Pending; onClose: () => void }) {
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null);
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [round, setRound] = useState(0);

  useEffect(() => {
    let alive = true;
    setChallenge(null);
    setCode('');
    bank
      .startOtp(pending.action, pending.params)
      .then((c) => alive && setChallenge(c))
      .catch((err) => {
        if (!alive) return;
        pending.reject(err);
        onClose();
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [round]);

  const submit = async () => {
    if (!challenge || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await pending.run({ id: challenge.id, code });
      pending.resolve(result);
      onClose();
    } catch (err) {
      if (err instanceof LarisaApiError && err.status === 403) {
        setError(err.message);
        setCode('');
        setBusy(false);
        return;
      }
      pending.reject(err);
      onClose();
    }
  };

  const cancel = () => {
    pending.resolve(undefined);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-[90] grid place-items-center bg-black/60 p-4" role="dialog" aria-modal="true" aria-label="Confirmare prin SMS">
      <div className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
        <h2 className="f-head text-lg font-bold">Confirmă prin SMS</h2>
        <p className="mt-1 text-sm text-muted">{pending.summary}</p>

        {challenge ? (
          <>
            <div className="mt-3 rounded-xl bg-ink p-3 text-sm text-white" aria-live="polite">
              <div className="mb-1 text-[11px] uppercase tracking-wider opacity-60">SMS către {challenge.phone} · demo</div>
              {challenge.sms}
            </div>
            <form
              className="mt-4 space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                void submit();
              }}
            >
              <input
                className="w-full rounded-xl border border-line px-4 py-3 text-center text-2xl tracking-[0.4em] outline-none focus:border-ruby"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                placeholder="••••••"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
                autoFocus
                aria-label="Cod SMS"
              />
              {error && (
                <p role="alert" className="text-sm font-semibold text-ruby">
                  {error}
                </p>
              )}
              <button type="submit" className="btn btn-ruby w-full" disabled={busy || code.length !== 6}>
                {busy ? '…' : 'Confirm'}
              </button>
            </form>
            <div className="mt-3 flex justify-between text-sm">
              <button type="button" className="font-semibold underline" onClick={() => { setError(null); setRound((n) => n + 1); }}>
                Cer cod nou
              </button>
              <button type="button" className="font-semibold text-muted" onClick={cancel}>
                Anulează
              </button>
            </div>
          </>
        ) : (
          <p className="mt-4 text-sm text-muted">Trimit codul…</p>
        )}
      </div>
    </div>
  );
}
