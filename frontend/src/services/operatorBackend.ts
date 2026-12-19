export interface OperatorSession {
  email: string;
  name: string;
  loggedInAt: string;
}

const SESSION_STORAGE_KEY = 'nistru_operator_session';
const CORPORATE_EMAIL_RE = /^[^\s@]+@nistrubanca\.md$/i;

const LARISA_API_URL = (import.meta.env.VITE_LARISA_API_URL ?? '').trim();

export const OPERATOR_CONFIG = {
  useMock: LARISA_API_URL.length === 0,
  endpoint: LARISA_API_URL ? `${LARISA_API_URL.replace(/\/+$/, '')}/operator` : '/api/operator',
};

function formatNameFromEmail(email: string): string {
  const local = email.split('@')[0] ?? 'Operator';
  return local
    .split(/[._-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase())
    .join(' ');
}

export function getOperatorSession(): OperatorSession | null {
  if (typeof window === 'undefined') return null;
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<OperatorSession>;
    if (typeof parsed.email !== 'string' || !CORPORATE_EMAIL_RE.test(parsed.email)) {
      return null;
    }
    return {
      email: parsed.email,
      name: typeof parsed.name === 'string' && parsed.name ? parsed.name : formatNameFromEmail(parsed.email),
      loggedInAt: typeof parsed.loggedInAt === 'string' ? parsed.loggedInAt : new Date().toISOString(),
    };
  } catch {
    return null;
  }
}

export function logoutOperator(): void {
  if (typeof window === 'undefined') return;
  window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
}

export async function loginOperator(emailInput: string, passwordInput: string): Promise<OperatorSession> {
  const email = emailInput.trim().toLowerCase();
  const password = passwordInput.trim();

  if (!CORPORATE_EMAIL_RE.test(email)) {
    throw new Error('Folosiți o adresă corporativă validă (@nistrubanca.md).');
  }
  if (!password) {
    throw new Error('Introduceți parola contului intern.');
  }

  if (!OPERATOR_CONFIG.useMock) {
    const res = await fetch(`${OPERATOR_CONFIG.endpoint}/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    if (!res.ok) {
      throw new Error('Autentificare eșuată. Verificați datele contului intern.');
    }
    const data = (await res.json()) as Partial<OperatorSession>;
    const session: OperatorSession = {
      email: data.email ?? email,
      name: data.name ?? formatNameFromEmail(email),
      loggedInAt: data.loggedInAt ?? new Date().toISOString(),
    };
    window.sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
    return session;
  }

  const session: OperatorSession = {
    email,
    name: formatNameFromEmail(email),
    loggedInAt: new Date().toISOString(),
  };
  window.sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
  return session;
}
