import {
  connectOperatorSocket,
  LARISA_CONFIG,
  LARISA_SYNC_CHANNEL,
  LarisaApiError,
  operatorApproveRequest,
  operatorGetSession,
  operatorListSessions,
  operatorLogin,
  operatorLogout,
  operatorRejectRequest,
  operatorReply,
  operatorResolve,
  operatorTakeover,
  type BackendMessage,
  type BackendRequest,
  type BackendSessionDetail,
  type ConversationSummary,
  type LarisaSyncEvent,
  type OperatorWsPayload,
} from './larisaBackend';

export interface OperatorSession {
  email: string;
  name: string;
  loggedInAt: string;
}

export type DepartmentCode =
  | 'CARD'
  | 'CREDIT'
  | 'TRANSFER'
  | 'FRAUD'
  | 'ACCOUNT'
  | 'APP'
  | 'HUMAN' // asked for a person
  | 'NONE'; // not about the bank

/** ai: Larisa is talking with the customer and nobody is needed. resolved: the conversation is closed. */
export type TicketStatus = 'waiting' | 'larisa_help' | 'active' | 'ai' | 'resolved';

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
  updatedAt?: string; // from the backend, so the age can keep counting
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
  isBackendSession?: boolean;
  fraudFlag?: boolean;
  /** Requests that Larisa prepared with the customer. The operator confirms or refuses them. */
  requests?: BackendRequest[];
  conversationSummary?: ConversationSummary;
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

export const OPERATOR_CONFIG = {
  useMock: LARISA_CONFIG.useMock,
  endpoint: LARISA_CONFIG.apiBase ? `${LARISA_CONFIG.apiBase}/api/operator` : '/api/operator',
};

export const INITIAL_AI_RESOLVED_BASE = 44; // + 3 recent AI items = 47 matching mockup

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
    quickActionLabel: 'Confirmă blocare card',
    quickActionResult:
      'Cardul clientului Ion Munteanu a fost blocat temporar și protocolul de securitate CARD a fost înregistrat.',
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
    quickActionResult:
      'Oferta orientativă Credit Simplu (9,8% fixă, până la 150 000 MDL, doar cu buletinul) a fost transmisă clientei.',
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
        text: 'Am explicat condițiile Credit Simplu (9,8% fixă, până la 150 000 MDL). Clienta a solicitat pregătirea cererii și verificare de eligibilitate cu un operator.',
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
    quickActionResult:
      'Verificare efectuată: sistemul MIA este operațional; s-a transmis clientului instrucțiunea de reîncercare după numărul de telefon.',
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
    rawTranscript:
      'vreau să fac perevod în Germania, merge prin MIA sau trebuie SWIFT și cât e procentul?',
    normalizedText:
      'Doresc să efectuez un transfer în Germania. Este disponibil prin MIA sau prin SWIFT și care este comisionul?',
    intent: 'TRANSFER_INTERNATIONAL',
    confidence: 54,
    latencyMs: 312,
    larisaQuestion:
      'Transfer în Germania prin MIA sau SWIFT (încredere 54%). Ce comision transmit clientului?',
    larisaActiveMin: 3,
    quickActionLabel: 'Transmite tarif SWIFT (0,15%, min. 15 EUR)',
    quickActionResult:
      'Larisa a transmis clientului: pentru Germania se folosește transferul SWIFT (MIA funcționează doar în RM), cu comision orientativ 0,15% (min. 15 EUR).',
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
    summary: 'Cum scot nalicica fără procente?',
    department: 'CARD',
    status: 'resolved',
    createdAgoMin: 4,
    timeLabel: 'acum 4 min',
    rawTranscript: 'cum scot nalicica fără procente',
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
        text: 'cum scot nalicica fără procente',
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
        text: 'Cursurile de azi: EUR 19.70 / 19.94 MDL, USD 18.12 / 18.36 MDL, RON 3.94 / 4.02 MDL.',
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
    quickActionResult:
      'Adresa și programul sucursalei Buiucani (Luni–Vineri 09:00–17:30) au fost transmise.',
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

function mapIntentToDepartment(intent?: string | null): DepartmentCode {
  const upper = (intent ?? '').toUpperCase();
  if (upper.includes('FRAUD')) return 'FRAUD';
  if (upper.includes('CARD') || upper.includes('NUMERAR')) return 'CARD';
  if (upper.includes('CREDIT')) return 'CREDIT';
  if (upper.includes('PLAT') || upper.includes('TRANSFER') || upper.includes('MIA')) return 'TRANSFER';
  if (upper.includes('APP') || upper.includes('LOGIN')) return 'APP';
  if (upper === 'HUMAN' || upper === 'NONE') return upper;
  return 'ACCOUNT';
}

function formatNowHHMM(iso?: string): string {
  const d = iso ? new Date(iso) : new Date();
  if (Number.isNaN(d.getTime())) {
    return new Date().toLocaleTimeString('ro-MD', { hour: '2-digit', minute: '2-digit' });
  }
  return d.toLocaleTimeString('ro-MD', { hour: '2-digit', minute: '2-digit' });
}

function computeMinutesAgo(iso: string): { mins: number; label: string } {
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return { mins: 0, label: 'chiar acum' };
  const diffMin = Math.max(0, Math.floor((Date.now() - ts) / 60000));
  if (diffMin === 0) return { mins: 0, label: 'chiar acum' };
  return { mins: diffMin, label: `acum ${diffMin} min` };
}

/** Recomputes "acum N min" from the backend time. Practice tickets have no time and stay as they are. */
export function refreshTicketAge(ticket: OperatorTicket): OperatorTicket {
  if (!ticket.updatedAt) return ticket;
  const ago = computeMinutesAgo(ticket.updatedAt);
  if (ago.mins === ticket.createdAgoMin) return ticket;
  return {
    ...ticket,
    createdAgoMin: ago.mins,
    timeLabel: ago.label,
    larisaActiveMin: ticket.larisaActiveMin == null ? undefined : ago.mins,
  };
}

function hasCustomerMessage(detail: BackendSessionDetail): boolean {
  return detail.messages.some((m) => m.sender === 'customer');
}

function mapBackendMessage(msg: BackendMessage): TicketMessage {
  const sender: TicketMessage['sender'] =
    msg.sender === 'customer' ? 'client' : msg.sender === 'ai_agent' ? 'larisa' : 'operator';
  return {
    id: msg.id,
    sender,
    text: msg.edited_text ?? msg.raw_text,
    time: formatNowHHMM(msg.created_at),
    voice: msg.input_type === 'voice',
  };
}

export function mapBackendSessionToTicket(
  detail: BackendSessionDetail,
  confidenceThreshold = 60,
): OperatorTicket {
  const customerMsgs = detail.messages.filter((m) => m.sender === 'customer');
  const lastCust = customerMsgs[customerMsgs.length - 1];
  const rawTranscript = lastCust ? (lastCust.edited_text ?? lastCust.raw_text) : detail.live_resume;
  const normalizedText = lastCust?.normalized_text ?? rawTranscript;
  // Messages sent while a human has the chat are not scored: show the last real score, never a default.
  const lastScored = [...customerMsgs].reverse().find((m) => m.probability != null);
  const rawProb = lastScored?.probability ?? 0;
  const confPct = Math.round(rawProb <= 1 ? rawProb * 100 : rawProb);
  const dept = mapIntentToDepartment(detail.department ?? lastCust?.department);
  const latency = (lastScored?.stt_ms ?? 0) + (lastScored?.route_ms ?? 0);
  const ago = computeMinutesAgo(detail.updated_at);

  const requests = detail.requests ?? [];
  const pendingRequest = requests.find((r) => r.status === 'pending' || r.status === 'approving');

  let status: TicketStatus;
  let resolvedByAi = false;
  if (detail.status === 'resolved') {
    status = 'resolved';
    resolvedByAi = Boolean(lastCust) && detail.messages.every((m) => m.sender !== 'operator');
  } else if (detail.control_mode === 'human') {
    status = 'active';
  } else if (detail.fraud_flag || pendingRequest) {
    status = 'waiting'; // a prepared request waits for this operator, like a customer who asked for a person
  } else if (detail.status === 'escalated' && lastCust?.action === 'human') {
    // The customer asked for a person, or Larisa handed the chat over: a person must answer now,
    // however sure or unsure the model was about the topic.
    status = 'waiting';
  } else if (detail.status === 'escalated' && confPct < confidenceThreshold) {
    status = 'larisa_help';
  } else if (detail.status === 'escalated' || lastCust?.action === 'human') {
    status = 'waiting';
  } else {
    status = 'ai'; // still open: only the customer or an operator can say that it is solved
  }

  return {
    id: detail.id,
    // A customer with an account is named "Name · Topic". Anonymous chats keep their number.
    clientName: `${detail.customer_alias || 'Client web'}${
      detail.has_account && detail.topic ? ` · ${detail.topic}` : ''
    }${detail.is_seeded ? ' · exemplu' : ''}`,
    initials: getInitials(detail.customer_alias || 'CW'),
    summary: pendingRequest ? `Cerere de confirmat: ${pendingRequest.title}` : rawTranscript || 'Sesiune nouă client',
    department: dept,
    status,
    createdAgoMin: ago.mins,
    timeLabel: ago.label,
    updatedAt: detail.updated_at,
    rawTranscript: rawTranscript || '—',
    normalizedText: normalizedText || '—',
    intent: detail.department ?? lastCust?.department ?? 'HUMAN',
    confidence: confPct,
    latencyMs: latency,
    larisaQuestion:
      status === 'larisa_help'
        ? `${normalizedText} (încredere ${confPct}%). Ce răspuns transmit clientului?`
        : undefined,
    larisaActiveMin: status === 'larisa_help' ? ago.mins : undefined,
    quickActionLabel:
      dept === 'FRAUD'
        ? 'Blochează urgent & alertează Antifraudă'
        : dept === 'CARD'
          ? 'Confirmă blocare card'
          : dept === 'CREDIT'
            ? 'Trimite ofertă Credit Simplu'
            : `Confirmă protocol ${dept}`,
    quickActionResult: `Acțiunea rapidă pentru departamentul ${dept} nu schimbă nimic în bancă.`,
    resolvedByAi,
    liveFromPublicSite: !detail.is_seeded,
    isBackendSession: true,
    fraudFlag: detail.fraud_flag,
    requests,
    conversationSummary: detail.conversation_summary ?? undefined,
    messages: detail.messages.map(mapBackendMessage),
  };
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
      name:
        typeof parsed.name === 'string' && parsed.name
          ? parsed.name
          : formatNameFromEmail(parsed.email),
      loggedInAt: typeof parsed.loggedInAt === 'string' ? parsed.loggedInAt : new Date().toISOString(),
    };
  } catch {
    return null;
  }
}

export function logoutOperator(): void {
  if (typeof window !== 'undefined') {
    window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
  }
  if (!OPERATOR_CONFIG.useMock) {
    void operatorLogout().catch(() => {});
  }
}

export async function loginOperator(
  emailInput: string,
  passwordInput: string,
): Promise<OperatorSession> {
  const email = emailInput.trim().toLowerCase();
  const password = passwordInput.trim();

  if (!CORPORATE_EMAIL_RE.test(email)) {
    throw new Error('Folosiți o adresă corporativă validă (@nistrubanca.md).');
  }
  if (!password) {
    throw new Error('Introduceți parola contului intern.');
  }

  if (!OPERATOR_CONFIG.useMock) {
    try {
      await operatorLogin({ email, password });
    } catch (err) {
      // Only fail on explicit 401/403 from backend; allow offline/mock demo fallback if backend is unreachable
      if (err instanceof LarisaApiError && (err.status === 401 || err.status === 403)) {
        throw new Error('Autentificare respinsă de server. Verificați datele contului intern.');
      }
    }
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
   OPERATOR DATA & REAL FASTAPI + WEBSOCKET INTEGRATION
   ============================================================ */

/** The dashboard shows only current chats: touched in the last hour, or still waiting for a person. */
export const DASHBOARD_RECENT_MINUTES = 60;

export async function fetchOperatorTickets(
  confidenceThreshold = 60,
): Promise<{ tickets: OperatorTicket[]; connectedToBackend: boolean; authRequired?: boolean }> {
  if (OPERATOR_CONFIG.useMock) {
    return { tickets: INITIAL_OPERATOR_TICKETS, connectedToBackend: false };
  }

  try {
    const sessions = await operatorListSessions(DASHBOARD_RECENT_MINUTES);
    const details = await Promise.all(
      sessions.map((s) => operatorGetSession(s.id).catch(() => null)),
    );
    const liveTickets = details
      .filter((d): d is BackendSessionDetail => d !== null && hasCustomerMessage(d))
      .map((d) => mapBackendSessionToTicket(d, confidenceThreshold));

    return { tickets: liveTickets, connectedToBackend: true };
  } catch (err) {
    if (err instanceof LarisaApiError && err.status === 401) {
      return { tickets: [], connectedToBackend: false, authRequired: true };
    }
    // Never fill the screen with invented customers when the server does not answer.
    return { tickets: [], connectedToBackend: false };
  }
}

export async function fetchSingleOperatorTicket(
  sessionId: string,
  confidenceThreshold = 60,
): Promise<OperatorTicket | null> {
  if (OPERATOR_CONFIG.useMock) return null;
  try {
    const detail = await operatorGetSession(sessionId);
    if (!hasCustomerMessage(detail)) return null;
    return mapBackendSessionToTicket(detail, confidenceThreshold);
  } catch {
    return null;
  }
}

export async function claimOperatorTicket(
  ticket: OperatorTicket,
): Promise<void> {
  if (OPERATOR_CONFIG.useMock || !ticket.isBackendSession) return;
  try {
    await operatorTakeover(ticket.id);
  } catch {
    // Keep optimistic local UI state if offline
  }
}

/** The operator confirms a prepared request. The bank does it and the customer is told in the chat. */
export async function approveOperatorRequest(requestId: string): Promise<BackendRequest> {
  return operatorApproveRequest(requestId);
}

/** The operator does not confirm it. The reason, if any, goes to the customer. */
export async function rejectOperatorRequest(requestId: string, note?: string): Promise<BackendRequest> {
  return operatorRejectRequest(requestId, note);
}

export async function resolveOperatorTicket(
  ticket: OperatorTicket,
): Promise<void> {
  if (OPERATOR_CONFIG.useMock || !ticket.isBackendSession) return;
  try {
    await operatorResolve(ticket.id);
  } catch {
    // Keep optimistic local UI state if offline
  }
}

export async function sendOperatorMessage(
  ticket: OperatorTicket,
  mode: 'client' | 'larisa',
  text: string,
): Promise<{ larisaRelay?: string }> {
  const relayText =
    mode === 'larisa'
      ? `Am actualizat răspunsul conform indicației operatorului: ${text}`
      : undefined;

  if (!OPERATOR_CONFIG.useMock && ticket.isBackendSession) {
    try {
      await operatorReply(ticket.id, mode === 'client' ? text : (relayText ?? text));
    } catch {
      // Keep local echo if backend is temporarily unreachable
    }
  }

  return relayText ? { larisaRelay: relayText } : {};
}

export function buildTicketFromSyncEvent(
  event: LarisaSyncEvent,
  confidenceThreshold = 60,
): OperatorTicket {
  const p = event.payload;
  const confPct = Math.round(p.confidence <= 1 ? p.confidence * 100 : p.confidence);
  const dept = mapIntentToDepartment(p.intent);
  const time = formatNowHHMM(p.timestamp);
  const needsHuman = p.intent === 'BLOCARE_CARD' || p.intent === 'FRAUD' || p.routeAction === 'human';
  const lowConfidence = confPct < confidenceThreshold;

  const status: TicketStatus = lowConfidence
    ? 'larisa_help'
    : needsHuman
      ? 'waiting'
      : 'resolved';

  const replyText = p.reply ?? '';

  return {
    id: p.sessionId ?? `live-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
    clientName: p.session?.customer_alias ?? 'Vizitator site · Live',
    initials: getInitials(p.session?.customer_alias ?? 'VL'),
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
    isBackendSession: Boolean(p.sessionId),
    quickActionLabel:
      dept === 'CARD'
        ? 'Confirmă acțiune CARD'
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
      ...(replyText
        ? [
            {
              id: `lm-l-${Date.now() + 1}`,
              sender: 'larisa' as const,
              text: replyText,
              time,
            },
          ]
        : []),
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

export function subscribeToOperatorWebSocket(
  onPayload: (payload: OperatorWsPayload) => void,
  onReconnect?: () => void,
): () => void {
  if (OPERATOR_CONFIG.useMock || typeof window === 'undefined') {
    return () => {};
  }
  return connectOperatorSocket(onPayload, onReconnect);
}
