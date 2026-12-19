import { useState } from 'react';
import { Mark } from '../components/Icons';
import {
  getOperatorSession,
  logoutOperator,
  type OperatorSession,
} from '../services/operatorBackend';
import { OperatorLogin } from './OperatorLogin';

export function OperatorPortal() {
  const [session, setSession] = useState<OperatorSession | null>(() => getOperatorSession());

  if (!session) {
    return <OperatorLogin onSuccess={setSession} />;
  }

  const handleLogout = () => {
    logoutOperator();
    setSession(null);
  };

  return (
    <div className="flex min-h-screen flex-col bg-warm text-ink">
      <header className="bg-white">
        <div className="mx-auto flex h-[64px] max-w-6xl items-center justify-between px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <Mark size={30} />
            <span className="f-head text-[19px] font-bold leading-none text-ink">
              Nistru Banca{' '}
              <span className="mx-1 font-normal text-muted/60" aria-hidden="true">
                ·
              </span>{' '}
              Portal Operator
            </span>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden text-[13.5px] font-medium text-muted sm:inline">
              {session.name} ({session.email})
            </span>
            <button
              type="button"
              onClick={handleLogout}
              className="rounded-full border border-line bg-white px-4 py-1.5 text-[13.5px] font-semibold text-ink transition hover:border-ruby hover:text-ruby"
            >
              Ieșire
            </button>
          </div>
        </div>
        <div className="border-y border-ruby/20 bg-white py-[3px]">
          <div className="ie-strip w-full" aria-hidden="true" />
        </div>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 py-12">
        <div className="w-full max-w-md rounded-[20px] border border-line bg-white p-8 text-center shadow-[0_26px_64px_-26px_rgba(11,11,13,0.12)]">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-line/70 bg-cream/65">
            <Mark size={28} />
          </div>
          <h1 className="f-head text-[22px] font-bold text-ink">Sesiune activă</h1>
          <p className="mt-2 text-[14px] text-muted">
            Autentificat ca <strong className="font-semibold text-ink">{session.email}</strong>.
          </p>
          <p className="mt-1 text-[13px] text-muted">
            Consola Operator va fi conectată aici imediat ce finalizezi designul dashboard-ului.
          </p>
          <button
            type="button"
            onClick={handleLogout}
            className="mt-6 inline-flex items-center justify-center rounded-[10px] bg-ink px-5 py-2.5 text-[14px] font-semibold text-white transition hover:bg-[#26262b]"
          >
            Ieșire din portal
          </button>
        </div>
      </main>

      <footer className="border-t border-line bg-warm/90 py-3.5 text-center">
        <span className="f-mono text-[12px] text-muted">Nistru Banca S.A. · Chișinău</span>
      </footer>
    </div>
  );
}
