import { useState, type FormEvent } from 'react';
import { IArrow, ILock, Mark } from '../components/Icons';
import { loginOperator, type OperatorSession } from '../services/operatorBackend';

interface OperatorLoginProps {
  onSuccess: (session: OperatorSession) => void;
}

function EyeIcon({ open }: { open: boolean }) {
  return (
    <svg
      width={18}
      height={18}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {open ? (
        <>
          <path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12Z" />
          <circle cx="12" cy="12" r="2.8" />
        </>
      ) : (
        <>
          <path d="M10.6 5.6A10.7 10.7 0 0 1 12 5.5c6.5 0 10 6.5 10 6.5a17.6 17.6 0 0 1-3.1 4" />
          <path d="M6.4 7.5A17.7 17.7 0 0 0 2 12s3.5 6.5 10 6.5a10.4 10.4 0 0 0 4.3-.9" />
          <path d="M9.9 9.9a2.8 2.8 0 0 0 4.2 4.2" />
          <path d="M3 3l18 18" />
        </>
      )}
    </svg>
  );
}

/**
 * Subtle geometric Moldovan embroidery ("ie / covor") linework watermark
 * framing the left and right margins of the warm canvas.
 */
function SideOrnament({ side }: { side: 'left' | 'right' }) {
  const mirror = side === 'right' ? 'scale(-1, 1)' : undefined;
  return (
    <svg
      viewBox="0 0 320 760"
      fill="none"
      aria-hidden="true"
      className={`pointer-events-none absolute top-0 hidden h-full w-[260px] select-none lg:block xl:w-[320px] ${
        side === 'left' ? 'left-0' : 'right-0'
      }`}
      style={{ transform: mirror }}
      preserveAspectRatio="xMinYMid slice"
    >
      <g stroke="#D9C5BA" strokeWidth="1" opacity="0.65">
        {/* Vertical architectural hairline framing */}
        <line x1="64" y1="0" x2="64" y2="760" opacity="0.6" />
        <line x1="184" y1="0" x2="184" y2="760" opacity="0.45" />

        {/* Upper diamond rosette */}
        <g transform="translate(124 148)">
          <path d="M0 -88 L88 0 L0 88 L-88 0 Z" />
          <path d="M0 -64 L64 0 L0 64 L-64 0 Z" />
          <path d="M0 -40 L40 0 L0 40 L-40 0 Z" />
          <path d="M0 -18 L18 0 L0 18 L-18 0 Z" />
          <path d="M0 -116 L20 -96 M0 -116 L-20 -96 M0 -116 L0 -88" />
        </g>

        {/* Central large nested diamond motif */}
        <g transform="translate(124 388)">
          <path d="M0 -122 L122 0 L0 122 L-122 0 Z" />
          <path d="M0 -96 L96 0 L0 96 L-96 0 Z" />
          <path d="M0 -70 L70 0 L0 70 L-70 0 Z" />
          <path d="M0 -44 L44 0 L0 44 L-44 0 Z" />
          <path d="M0 -22 L22 0 L0 22 L-22 0 Z" />
          <path d="M0 -9 L9 0 L0 9 L-9 0 Z" />
          {/* Side diamond accent */}
          <path d="M148 -18 L166 0 L148 18 L130 0 Z" />
          {/* Corner small diamonds */}
          <path d="M-76 -92 L-64 -80 L-76 -68 L-88 -80 Z" />
          <path d="M76 -92 L88 -80 L76 -68 L64 -80 Z" />
          <path d="M-76 68 L-64 80 L-76 92 L-88 80 Z" />
          <path d="M76 68 L88 80 L76 92 L64 80 Z" />
        </g>

        {/* Lower diamond rosette */}
        <g transform="translate(124 628)">
          <path d="M0 -88 L88 0 L0 88 L-88 0 Z" />
          <path d="M0 -64 L64 0 L0 64 L-64 0 Z" />
          <path d="M0 -40 L40 0 L0 40 L-40 0 Z" />
          <path d="M0 -18 L18 0 L0 18 L-18 0 Z" />
        </g>

        {/* Left edge partial stars */}
        <g transform="translate(0 268)">
          <path d="M0 -48 L48 0 L0 48" />
          <path d="M0 -26 L26 0 L0 26" />
        </g>
        <g transform="translate(0 510)">
          <path d="M0 -48 L48 0 L0 48" />
          <path d="M0 -26 L26 0 L0 26" />
        </g>
      </g>
    </svg>
  );
}

export function OperatorLogin({ onSuccess }: OperatorLoginProps) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (submitting) return;
    setError(null);
    setSubmitting(true);

    try {
      const session = await loginOperator(email, password);
      onSuccess(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Nu s-a putut efectua autentificarea.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-warm text-ink">
      {/* Top Bar (top-right green pill badge intentionally omitted) */}
      <header className="bg-white">
        <div className="mx-auto flex h-[64px] max-w-6xl items-center justify-between px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <Mark size={30} />
            <span className="f-head text-[19px] font-bold leading-none text-ink">
              Nistru Banca{' '}
              <span className="mx-1 font-bold text-ink/60" aria-hidden="true">
                ·
              </span>{' '}
              Portal Operator
            </span>
          </div>
        </div>
        <div className="border-y border-ruby/20 bg-white py-[3px]">
          <div className="ie-strip w-full" aria-hidden="true" />
        </div>
      </header>

      {/* Main Warm Canvas + Centered Login Card */}
      <main className="relative flex flex-1 items-center justify-center overflow-hidden px-4 py-12">
        <SideOrnament side="left" />
        <SideOrnament side="right" />

        <div
          className="relative z-10 w-full max-w-[468px] rounded-[20px] border border-line bg-white px-7 py-9 sm:px-10 sm:py-10"
          style={{ boxShadow: '0 26px 64px -26px rgba(11, 11, 13, 0.16)' }}
        >
          <div className="mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-2xl border border-line/70 bg-cream/65">
            <Mark size={34} />
          </div>

          <h1 className="f-head text-center text-[27px] font-bold leading-tight text-ink">
            Autentificare operator
          </h1>
          <p className="mt-2 text-center text-[13.5px] leading-relaxed text-muted">
            Introduceți datele contului intern pentru a accesa consola Larisa
          </p>

          <form className="mt-7 space-y-4" onSubmit={(e) => void handleSubmit(e)} noValidate>
            <div>
              <label htmlFor="operator-email" className="mb-1.5 block text-[13px] font-medium text-[#2B2B30]">
                Email corporativ
              </label>
              <input
                id="operator-email"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (error) setError(null);
                }}
                placeholder="elena.rusu@nistrubanca.md"
                className="w-full rounded-[10px] border border-[#DCD6D0] bg-white px-3.5 py-2.5 text-[14.5px] text-ink placeholder:text-muted/65 transition focus:border-ruby focus:outline-none focus:ring-2 focus:ring-ruby/15"
              />
            </div>

            <div>
              <label htmlFor="operator-password" className="mb-1.5 block text-[13px] font-medium text-[#2B2B30]">
                Parolă
              </label>
              <div className="relative">
                <input
                  id="operator-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (error) setError(null);
                  }}
                  placeholder="••••••••••••"
                  className="w-full rounded-[10px] border border-[#DCD6D0] bg-white py-2.5 pl-3.5 pr-10 text-[14.5px] text-ink placeholder:text-muted/65 transition focus:border-ruby focus:outline-none focus:ring-2 focus:ring-ruby/15"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-muted transition hover:text-ink"
                  aria-label={showPassword ? 'Ascunde parola' : 'Arată parola'}
                >
                  <EyeIcon open={!showPassword} />
                </button>
              </div>
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-[10px] border border-ruby/25 bg-[#FFF5F6] px-3 py-2 text-[13px] font-medium text-ruby"
              >
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="mt-2 flex h-[46px] w-full items-center justify-center gap-2 rounded-[10px] bg-ruby px-5 text-[15px] font-semibold text-white transition hover:bg-[#8D0D25] disabled:opacity-60"
            >
              <span>{submitting ? 'Se verifică…' : 'Intră în portal'}</span>
              {!submitting && <IArrow size={17} />}
            </button>
          </form>

          <p className="mt-5 flex items-center justify-center gap-1.5 text-center text-[12px] text-muted">
            <ILock size={13} />
            <span>Acces privat doar pe bază de invitație emisă de administrator.</span>
          </p>
        </div>
      </main>

      {/* Minimalist Footer */}
      <footer className="border-t border-line bg-warm/90 py-3.5 text-center">
        <span className="f-mono text-[12px] text-muted">Nistru Banca S.A. · Chișinău</span>
      </footer>
    </div>
  );
}
