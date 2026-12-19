import {
  LARISA_SYNC_CHANNEL,
  type LarisaSyncEvent,
} from './larisaBackend';

export interface OperatorSession {
  email: string;
  name: string;
  loggedInAt: string;
}

export type DepartmentCode = 'CARD' | 'CREDIT' | 'TRANSFER' | 'FRAUD' | 'ACCOUNT' | 'APP';

export type TicketStatus = 'waiting' | 'larisa_help' | 'active' | 'resolved';

export interface TicketMessage {
  id: string;
  sender: 'client' | 'larisa' | 'operator' | 'operator_to_larisa' | 'system';
  text: string;
  time: string;
  voice?: boolean;
}

export interface OperatorTicket {
  id: string;
  clientName: string;
  initials: string;
  summary: string;
  department: DepartmentCode;
  status: TicketStatus;
  createdAgoMin: number;
  timeLabel: string;
  rawTranscript: string;
  normalizedText: string;
  intent: string;
  confidence: number; // 0..100
  latencyMs: number;
  assignedOperator?: string;
  larisaQuestion?: string;
  larisaActiveMin?: number;
  quickActionLabel: string;
  quickActionResult: string;
  quickActionDone?: boolean;
  resolvedByAi?: boolean;
  liveFromPublicSite?: boolean;
  messages: TicketMessage[];
}

export interface DepartmentSummary {
  code: DepartmentCode;
  name: string;
  description: string;
  slaTarget: string;
  automationPct: number;
  operatorsOnline: number;
}

const SESSION_STORAGE_KEY = 'nistru_operator_session';
const CORPORATE_EMAIL_RE = /^[^\s@]+@nistrubanca\.md$/i;

const LARISA_API_URL = (import.meta.env.VITE_LARISA_API_URL ?? '').trim();

export const OPERATOR_CONFIG = {
  useMock: LARISA_API_URL.length === 0,
  endpoint: LARISA_API_URL ? `${LARISA_API_URL.replace(/\/+$/, '')}/operator` : '/api/operator',
};

export const INITIAL_AI_RESOLVED_BASE = 44; // + 3 recent AI items in list = 47 matching mockup

export const DEPARTMENTS: DepartmentSummary[] = [
  {
    code: 'CARD',
    name: 'Carduri și Bancomate',
    description: 'Blocări urgente, carduri pierdute, retrageri numerar și emitere Card Nistru.',
    slaTarget: '< 2 min',
    automationPct: 86,
    operatorsOnline: 4,
  },
  {
    code: 'CREDIT',
    name: 'Credite Retail MDL',
    description: 'Credit Simplu fără adeverință de salariu, simulări DAE și pre-aprobări.',
    slaTarget: '< 5 min',
    automationPct: 79,
    operatorsOnline: 3,
  },
  {
    code: 'TRANSFER',
    name: 'Plăți, MIA și SWIFT',
    description: 'Transferuri MIA instant, plăți internaționale SWIFT și comisioane valutare.',
    slaTarget: '< 4 min',
    automationPct: 81,
    operatorsOnline: 3,
  },
  {
    code: 'FRAUD',
    name: 'Antifraudă & Securitate',
    description: 'Prioritate maximă: tranzacții neautorizate, apeluri suspecte și coduri SMS.',
    slaTarget: '< 1 min',
    automationPct: 100,
    operatorsOnline: 2,
  },
  {
    code: 'ACCOUNT',
    name: 'Conturi, Depozite & Curs',
    description: 'Depozit Tezaur, extrase, curs valutar MDL și programul sucursalelor.',
    slaTarget: '< 5 min',
    automationPct: 94,
    operatorsOnline: 2,
  },
  {
    code: 'APP',
    name: 'Suport Aplicație & Acces',
    description: 'Autentificare Online Banking, resetare parole și erori tehnice.',
    slaTarget: '< 6 min',
    automationPct: 82,
    operatorsOnline: 2,
  },
];

export const INITIAL_OPERATOR_TICKETS: OperatorTicket[] = [
  {
    id: 'tk-101',
    clientName: 'Ion Munteanu',
    initials: 'IM',
    summary: 'Vreau să blochez cardul, l-am pierdut la piață',
    department: 'CARD',
    status: 'waiting',
    createdAgoMin: 2,
    timeLabel: 'acum 2 min',
    rawTranscript: 'vreu să blochez cardu l-am pierdut la piață',
    normalizedText: 'Doresc să blochez cardul, deoarece l-am pierdut la piață.',
    intent: 'BLOCARE_CARD',
    confidence: 97,
    latencyMs: 290,
    quickActionLabel: 'Confirmă blocare card (demo)',
    quickActionResult: 'Cardul clientului Ion Munteanu a fost blocat temporar și protocolul de securitate CARD a fost înregistrat.',
    messages: [
      {
        id: 'm-101-1',
        sender: 'client',
        text: 'vreu să blochez cardu l-am pierdut la piață',
        time: '22:26',
        voice: true,
      },
      {
        id: 'm-101-2',
        sender: 'larisa',
        text: 'Am detectat o cerere urgentă de blocare card (97%). Am prezentat pașii imediați și am transmis conversația în coada de priorități CARD pentru confirmare de către operator.',
        time: '22:26',
      },
    ],
  },
  {
    id: 'tk-102',
    clientName: 'Ana Ciobanu',
    initials: 'AC',
    summary: 'Credit fără spravcă de salariu',
    department: 'CREDIT',
    status: 'waiting',
    createdAgoMin: 5,
    timeLabel: 'acum 5 min',
    rawTranscript: 'îmi trebuie un credit fără spravcă de salariu',
    normalizedText: 'Am nevoie de un credit fără adeverință de salariu.',
    intent: 'CREDIT_FARA_ADEVERINTA',
    confidence: 93,
    latencyMs: 315,
    quickActionLabel: 'Trimite ofertă Credit Simplu 9,8%',
    quickActionResult: 'Oferta orientativă Credit Simplu (9,8% fixă, până la 150 000 MDL, doar cu buletinul) a fost transmisă clientei.',
    messages: [
      {
        id: 'm-102-1',
        sender: 'client',
        text: 'îmi trebuie un credit fără spravcă de salariu',
        time: '22:23',
        voice: true,
      },
      {
        id: 'm-102-2',
        sender: 'larisa',
        text: 'Am explicat condițiile Credit Simplu (9,8% fixă, până la 150 000 MDL). Clienta a solicitat pregătirea cererii demo și verificare de eligibilitate cu un operator.',
        time: '22:23',
      },
    ],
  },
  {
    id: 'tk-103',
    clientName: 'Vasile Ursu',
    initials: 'VU',
    summary: 'Eroare transfer MIA',
    department: 'TRANSFER',
    status: 'waiting',
    createdAgoMin: 11,
    timeLabel: 'acum 11 min',
    rawTranscript: 'nu trece perevodu prin MIA îmi dă o eroare',
    normalizedText: 'Nu se procesează transferul prin MIA, aplicația afișează o eroare.',
    intent: 'EROARE_TRANSFER_MIA',
    confidence: 89,
    latencyMs: 298,
    quickActionLabel: 'Verifică limită MIA instant',
    quickActionResult: 'Verificare efectuată: sistemul MIA este operațional; s-a transmis clientului instrucțiunea de reîncercare după numărul de telefon.',
    messages: [
      {
        id: 'm-103-1',
        sender: 'client',
        text: 'nu trece perevodu prin MIA îmi dă o eroare',
        time: '22:17',
        voice: false,
      },
      {
        id: 'm-103-2',
        sender: 'larisa',
        text: 'Am încadrat solicitarea în departamentul TRANSFER (89%). Deoarece este vorba de o eroare la o tranzacție activă, am escaladat către un operator.',
        time: '22:17',
      },
    ],
  },
  {
    id: 'tk-104',
    clientName: 'Sergiu Rotaru',
    initials: 'SR',
    summary: 'Transfer în Germania prin MIA sau SWIFT',
    department: 'TRANSFER',
    status: 'larisa_help',
    createdAgoMin: 3,
    timeLabel: 'acum 3 min',
    rawTranscript: 'vreau să fac perevod în Germania, merge prin MIA sau trebuie SWIFT și cât e procentul?',
    normalizedText: 'Doresc să efectuez un transfer în Germania. Este disponibil prin MIA sau prin SWIFT și care este comisionul?',
    intent: 'TRANSFER_INTERNATIONAL',
    confidence: 54,
    latencyMs: 312,
    larisaQuestion: 'Transfer în Germania prin MIA sau SWIFT (încredere 54%). Ce comision transmit clientului?',
    larisaActiveMin: 3,
    quickActionLabel: 'Transmite tarif SWIFT (0,15%, min. 15 EUR)',
    quickActionResult: 'Larisa a transmis clientului: pentru Germania se folosește transferul SWIFT (MIA funcționează doar în RM), cu comision orientativ 0,15% (min. 15 EUR).',
    messages: [
      {
        id: 'm-104-1',
        sender: 'client',
        text: 'vreau să fac perevod în Germania, merge prin MIA sau trebuie SWIFT și cât e procentul?',
        time: '22:25',
        voice: true,
      },
      {
        id: 'm-104-2',
        sender: 'larisa',
        text: 'Încredere sub pragul de 60% (54%): clientul întreabă despre transfer internațional în Germania (MIA vs. SWIFT) și comisionul exact. Aștept confirmarea operatorului înainte de a răspunde.',
        time: '22:25',
      },
    ],
  },
  {
    id: 'tk-105',
    clientName: 'Client public · Web',
    initials: 'CP',
    summary: 'Cum scot nalișca fără procente?',
    department: 'CARD',
    status: 'resolved',
    createdAgoMin: 4,
    timeLabel: 'acum 4 min',
    rawTranscript: 'cum scot nalișca fără procente',
    normalizedText: 'Cum pot retrage numerar fără comision?',
    intent: 'RETRAGERE_NUMERAR_FARA_COMISION',
    confidence: 98,
    latencyMs: 272,
    resolvedByAi: true,
    quickActionLabel: 'Trimite hartă bancomate 0%',
    quickActionResult: 'Lista bancomatelor Nistru Banca cu 0% comision a fost trimisă.',
    messages: [
      {
        id: 'm-105-1',
        sender: 'client',
        text: 'cum scot nalișca fără procente',
        time: '22:24',
        voice: true,
      },
      {
        id: 'm-105-2',
        sender: 'larisa',
        text: 'Retragi numerarul fără comision de la bancomatele Nistru Banca (0% comision până la 5 000 MDL/lună; alte bancomate: 1%, min. 10 MDL).',
        time: '22:24',
      },
    ],
  },
  {
    id: 'tk-106',
    clientName: 'Client public · Web',
    initials: 'CP',
    summary: 'Curs EUR astăzi',
    department: 'ACCOUNT',
    status: 'resolved',
    createdAgoMin: 12,
    timeLabel: 'acum 12 min',
    rawTranscript: 'care e cursul euro azi',
    normalizedText: 'Care este cursul valutar al euro astăzi?',
    intent: 'CURS_VALUTAR',
    confidence: 99,
    latencyMs: 255,
    resolvedByAi: true,
    quickActionLabel: 'Retrimite curs valutar MDL',
    quickActionResult: 'Tabelul cursului valutar EUR / USD / RON a fost retrimis.',
    messages: [
      {
        id: 'm-106-1',
        sender: 'client',
        text: 'care e cursul euro azi',
        time: '22:16',
        voice: false,
      },
      {
        id: 'm-106-2',
        sender: 'larisa',
        text: 'Cursurile de azi (demo): EUR 19.70 / 19.94 MDL, USD 18.12 / 18.36 MDL, RON 3.94 / 4.02 MDL.',
        time: '22:16',
      },
    ],
  },
  {
    id: 'tk-107',
    clientName: 'Client public · Web',
    initials: 'CP',
    summary: 'Program sucursală Buiucani',
    department: 'ACCOUNT',
    status: 'resolved',
    createdAgoMin: 25,
    timeLabel: 'acum 25 min',
    rawTranscript: 'până la cât lucrează sucursala de la Buiucani?',
    normalizedText: 'Care este programul de lucru al sucursalei Buiucani?',
    intent: 'PROGRAM_SUCURSALA',
    confidence: 97,
    latencyMs: 288,
    resolvedByAi: true,
    quickActionLabel: 'Trimite adresă Buiucani',
    quickActionResult: 'Adresa și programul sucursalei Buiucani (Luni–Vineri 09:00–17:30) au fost transmise.',
    messages: [
      {
        id: 'm-107-1',
        sender: 'client',
        text: 'până la cât lucrează sucursala de la Buiucani?',
        time: '22:03',
        voice: false,
      },
      {
        id: 'm-107-2',
        sender: 'larisa',
        text: 'Sucursala Nistru Banca Buiucani funcționează de luni până vineri între 09:00 și 17:30, iar bancomatul Cash-In/Cash-Out este disponibil 24/7.',
        time: '22:03',
      },
    ],
  },
];

function formatNameFromEmail(email: string): string {
  const local = email.split('@')[0] ?? 'Operator';
  return local
    .split(/[._-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase())
    .join(' ');
}

export function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'OP';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
}

export function getFirstName(name: string): string {
  return name.trim().split(/\s+/)[0] || 'Operator';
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

/* ============================================================
   OPERATOR DATA & API HOOKS (VITE_LARISA_API_URL ready)
   ============================================================ */

export async function fetchOperatorTickets(): Promise<OperatorTicket[]> {
  if (!OPERATOR_CONFIG.useMock) {
    const res = await fetch(`${OPERATOR_CONFIG.endpoint}/tickets`);
    if (res.ok) {
      return (await res.json()) as OperatorTicket[];
    }
  }
  return INITIAL_OPERATOR_TICKETS;
}

export async function claimOperatorTicket(ticketId: string, operatorEmail: string): Promise<void> {
  if (OPERATOR_CONFIG.useMock) return;
  await fetch(`${OPERATOR_CONFIG.endpoint}/tickets/${encodeURIComponent(ticketId)}/claim`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ operatorEmail }),
  });
}

export async function resolveOperatorTicket(ticketId: string, operatorEmail: string): Promise<void> {
  if (OPERATOR_CONFIG.useMock) return;
  await fetch(`${OPERATOR_CONFIG.endpoint}/tickets/${encodeURIComponent(ticketId)}/resolve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ operatorEmail }),
  });
}

export async function sendOperatorMessage(
  ticketId: string,
  mode: 'client' | 'larisa',
  text: string,
): Promise<{ larisaRelay?: string }> {
  if (!OPERATOR_CONFIG.useMock) {
    const res = await fetch(`${OPERATOR_CONFIG.endpoint}/tickets/${encodeURIComponent(ticketId)}/reply`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, text }),
    });
    if (res.ok) {
      return (await res.json()) as { larisaRelay?: string };
    }
  }
  if (mode === 'larisa') {
    return {
      larisaRelay: `Am actualizat răspunsul conform indicației operatorului: ${text}`,
    };
  }
  return {};
}

function mapIntentToDepartment(intent: string): DepartmentCode {
  const upper = intent.toUpperCase();
  if (upper.includes('FRAUD')) return 'FRAUD';
  if (upper.includes('CARD') || upper.includes('NUMERAR')) return 'CARD';
  if (upper.includes('CREDIT')) return 'CREDIT';
  if (upper.includes('PLAT') || upper.includes('TRANSFER') || upper.includes('MIA')) return 'TRANSFER';
  if (upper.includes('APP') || upper.includes('LOGIN')) return 'APP';
  return 'ACCOUNT';
}

function formatNowHHMM(iso?: string): string {
  const d = iso ? new Date(iso) : new Date();
  return d.toLocaleTimeString('ro-MD', { hour: '2-digit', minute: '2-digit' });
}

export function buildTicketFromSyncEvent(
  event: LarisaSyncEvent,
  confidenceThreshold = 60,
): OperatorTicket {
  const p = event.payload;
  const confPct = Math.round(p.confidence <= 1 ? p.confidence * 100 : p.confidence);
  const dept = mapIntentToDepartment(p.intent);
  const time = formatNowHHMM(p.timestamp);
  const needsHuman = p.intent === 'BLOCARE_CARD' || p.intent === 'FRAUD';
  const lowConfidence = confPct < confidenceThreshold;

  const status: TicketStatus = lowConfidence
    ? 'larisa_help'
    : needsHuman
      ? 'waiting'
      : 'resolved';

  return {
    id: `live-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
    clientName: 'Vizitator site · Live',
    initials: 'VL',
    summary: p.rawTranscript || p.normalizedText || 'Mesaj client live',
    department: dept,
    status,
    createdAgoMin: 0,
    timeLabel: 'chiar acum',
    rawTranscript: p.rawTranscript,
    normalizedText: p.normalizedText,
    intent: p.intent,
    confidence: confPct,
    latencyMs: p.latencyMs,
    larisaQuestion: lowConfidence
      ? `${p.normalizedText} (încredere ${confPct}%). Ce răspuns transmit clientului?`
      : undefined,
    larisaActiveMin: lowConfidence ? 1 : undefined,
    resolvedByAi: status === 'resolved',
    liveFromPublicSite: true,
    quickActionLabel:
      dept === 'CARD'
        ? 'Confirmă acțiune CARD (demo)'
        : dept === 'CREDIT'
          ? 'Trimite ofertă Credit Simplu'
          : 'Confirmă protocol departament',
    quickActionResult: `Acțiunea rapidă pentru departamentul ${dept} a fost executată și înregistrată în jurnalul local.`,
    messages: [
      {
        id: `lm-u-${Date.now()}`,
        sender: 'client',
        text: p.rawTranscript || p.normalizedText,
        time,
        voice: p.isVoice,
      },
      {
        id: `lm-l-${Date.now() + 1}`,
        sender: 'larisa',
        text: p.reply,
        time,
      },
    ],
  };
}

export function subscribeToLarisaSync(
  onEvent: (event: LarisaSyncEvent) => void,
): () => void {
  if (typeof window === 'undefined' || typeof BroadcastChannel === 'undefined') {
    return () => {};
  }
  const channel = new BroadcastChannel(LARISA_SYNC_CHANNEL);
  channel.onmessage = (evt: MessageEvent<LarisaSyncEvent>) => {
    if (evt.data && evt.data.type === 'LARISA_NEW_INTERACTION') {
      onEvent(evt.data);
    }
  };
  return () => {
    channel.close();
  };
}
