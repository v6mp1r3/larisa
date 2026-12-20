export interface FxRate {
  code: string;
  buy: number;
  sell: number;
}

export interface LarisaActionPayload {
  title: string;
  rows: Array<[string, string]>;
  cta?: string;
  ctaReply?: string;
}

export interface LarisaAction {
  type: string;
  payload?: LarisaActionPayload;
}

export interface LarisaAudioBlob extends Blob {
  mockPhrase?: string;
  isSyntheticDemo?: boolean;
  spokenTranscript?: string;
}

export interface LarisaRequest {
  audioBlob?: LarisaAudioBlob | null;
  text?: string;
}

export interface BackendMessage {
  id: string;
  session_id: string;
  sender: 'customer' | 'ai_agent' | 'operator';
  input_type: 'voice' | 'text';
  raw_text: string;
  normalized_text?: string | null;
  edited_text?: string | null;
  department?: string | null;
  probability?: number | null;
  all_scores?: Record<string, number> | null;
  action?: RouteAction | null;
  stt_ms?: number | null;
  route_ms?: number | null;
  created_at: string;
}

export interface ConversationSummary {
  headline: string;
  department: string;
  department_name: string;
  risk_level: 'high' | 'medium' | 'normal';
  status_note: string;
  topics_discussed: string[];
  key_points: string[];
  extracted_facts: string[];
  recommended_action: string;
  turn_count: number;
  updated_at: string;
}

export interface BackendSession {
  id: string;
  customer_alias: string;
  status: 'active' | 'escalated' | 'resolved';
  control_mode: 'ai' | 'human';
  department?: string | null;
  fraud_flag: boolean;
  live_resume: string;
  conversation_summary?: ConversationSummary | null;
  is_seeded: boolean;
  /** Very short chat name, for example "Card" or "Credit". */
  topic?: string | null;
  /** True when the chat belongs to a signed-in customer. */
  has_account?: boolean;
  /** Requests that Larisa prepared and an operator has not decided yet. */
  pending_requests?: number;
  created_at: string;
  updated_at: string;
}

/** A bank request that Larisa prepared with the customer. An operator confirms it or not. */
export interface BackendRequest {
  id: string;
  session_id: string;
  customer_name: string;
  service: 'credit_open' | 'credit_close' | 'deposit_open' | 'payment' | string;
  title: string;
  rows: { label: string; value: string }[];
  status: 'pending' | 'approving' | 'approved' | 'rejected' | 'failed';
  note?: string | null;
  result_text?: string | null;
  created_at: string;
  decided_at?: string | null;
}

/** One line of a chat list: a customer's own history, or the operators' history tab. */
export interface ChatListItem {
  id: string;
  customer_alias: string;
  status: 'active' | 'escalated' | 'resolved';
  control_mode: 'ai' | 'human';
  department?: string | null;
  fraud_flag: boolean;
  is_seeded: boolean;
  topic?: string | null;
  has_account: boolean;
  message_count: number;
  preview: string;
  created_at: string;
  updated_at: string;
}

export interface BackendSessionDetail extends BackendSession {
  messages: BackendMessage[];
  requests?: BackendRequest[];
}

/** clarify: Larisa asked the customer a question instead of calling a person. */
export type RouteAction = 'auto' | 'human' | 'clarify';

export type BankingTab = 'card_open' | 'credit_open' | 'credit_close' | 'deposit_open' | 'payment' | 'bill' | 'exchange';

export interface BackendTurnResponse {
  customer_message: BackendMessage;
  ai_message: BackendMessage | null;
  session: BackendSession;
  spoken_text_en?: string | null;
  login_required?: boolean;
  banking_hint?: BankingTab | null;
  quick_replies?: string[];
  /** A confirmation code message Larisa just sent to the customer's phone. Never saved in the chat. */
  sms?: string | null;
}

export interface LarisaResponse {
  messageId?: string;
  sessionId?: string;
  session?: BackendSession;
  rawTranscript: string;
  normalizedText: string;
  intent: string;
  confidence: number;
  allScores?: Record<string, number> | null;
  routeAction?: RouteAction | null;
  fraudFlag?: boolean;
  sttMs?: number | null;
  routeMs?: number | null;
  reply: string | null;
  spokenTextEn?: string | null;
  audioUrl?: string | null;
  action: LarisaAction | null;
  loginRequired?: boolean;
  bankingHint?: BankingTab | null;
  quickReplies?: string[];
  sms?: string | null;
  latencyMs: number;
}

export interface CustomerWsPayload {
  event: 'operator_joined' | 'operator_left' | 'operator_message' | 'session_resolved' | string;
  session?: BackendSession;
  message?: BackendMessage;
  /** Buttons under the message, for example to accept a credit offer. */
  quick_replies?: string[];
  request?: BackendRequest;
}

export interface OperatorWsPayload {
  event:
    | 'session_created'
    | 'message_added'
    | 'resume_updated'
    | 'escalation_alert'
    | 'control_mode_changed'
    | string;
  session?: BackendSession;
  message?: BackendMessage;
  ai_message?: BackendMessage | null;
}

export class LarisaApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export const FX_BASE: FxRate[] = [
  { code: 'EUR', buy: 19.7, sell: 19.94 },
  { code: 'USD', buy: 18.12, sell: 18.36 },
  { code: 'RON', buy: 3.94, sell: 4.02 },
];

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

const stripDia = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

interface Scenario {
  id: string;
  department: string;
  intent: string;
  confidence: number;
  phrase: string;
  raw: string;
  normalized: string;
  test: RegExp;
  reply: string;
  action: LarisaAction;
}

const SCENARIOS: Scenario[] = [
  {
    id: 'block',
    department: 'CARD',
    intent: 'CARD',
    confidence: 0.97,
    phrase: 'Vreau să blochez cardul, l-am pierdut la piață',
    raw: 'vreu să blochez cardu l-am pierdut la piață',
    normalized: 'Vreau să blochez cardul, l-am pierdut la piață',
    test: /bloc|pierdut|pierd|furat|furt/,
    reply: 'Îmi pare rău! Dacă ți-ai pierdut cardul, blochează-l cât mai repede. Iată cum:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Card pierdut · pașii de urmat',
        rows: [
          ['1. Online Banking', 'Carduri → Blochează'],
          ['2. Linia băncii 24/7', '+373 XX XXX XXX'],
          ['3. Sucursala', 'cu buletinul'],
        ],
      },
    },
  },
  {
    id: 'credit',
    department: 'CREDIT',
    intent: 'CREDIT',
    confidence: 0.93,
    phrase: 'Îmi trebuie un credit fără spravcă de salariu',
    raw: 'îmi trebuie un credit fără spravcă de salariu',
    normalized: 'Îmi trebuie un credit fără справка de salariu',
    test: /credit|кредит|imprumut|spravc|справк|adeverin/,
    reply: 'Se poate. Îți analizăm încasările, fără adeverință de la angajator. Ofertă orientativă:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Credit Simplu · ofertă orientativă',
        rows: [
          ['Dobândă', '9,8% fixă'],
          ['Sumă maximă', '150 000 MDL'],
          ['Termen', 'până la 60 de luni'],
          ['Acte necesare', 'doar buletinul'],
        ],
        cta: 'Pregătește cererea',
        ctaReply:
          'Cererea este pregătită. Îți trimit documentele spre semnare digitală.',
      },
    },
  },
  {
    id: 'cash',
    department: 'CARD',
    intent: 'CARD',
    confidence: 0.91,
    phrase: 'Cum scot nalicica fără procente?',
    raw: 'cum scot nalicica fără procente',
    normalized: 'Cum scot наличка fără procente?',
    test: /nalic|nalis|наличк|numerar|retrag|scot|bancomat/,
    reply: 'Retragi numerarul fără comision de la bancomatele Nistru Banca. Pe scurt:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Retragere numerar · tarife',
        rows: [
          ['Bancomate Nistru Banca', '0% comision'],
          ['Limită fără comision', '5 000 MDL / lună'],
          ['Alte bancomate', '1% (min. 10 MDL)'],
        ],
      },
    },
  },
  {
    id: 'deposit',
    department: 'ACCOUNT',
    intent: 'ACCOUNT',
    confidence: 0.9,
    phrase: 'Ce dobândă am la Depozit Tezaur?',
    raw: 'ce dobândă am la depozit tezaur',
    normalized: 'Ce dobândă am la Depozit Tezaur?',
    test: /depozit|депозит|dobanda|economis|tezaur/,
    reply: 'Depozit Tezaur are dobânda de 7,25% pe an, plătită lunar:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Depozit Tezaur · ofertă',
        rows: [
          ['Dobândă', '7,25% / an'],
          ['Plata dobânzii', 'lunar'],
          ['Termen', '3 – 24 de luni'],
          ['Sumă minimă', '1 000 MDL'],
        ],
        cta: 'Deschide depozit',
        ctaReply: 'Perfect. În versiunea reală, depozitul s-ar deschide direct din Online Banking.',
      },
    },
  },
  {
    id: 'payments',
    department: 'TRANSFER',
    intent: 'TRANSFER',
    confidence: 0.9,
    phrase: 'Cât costă un transfer între conturi?',
    raw: 'cât costă un transfer între conturi',
    normalized: 'Cât costă un transfer între conturi?',
    test: /plat|плат|transfer|перевод|factur|recurent/,
    reply: 'Transferurile între conturile Nistru Banca costă 0 MDL. Pe scurt:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Plăți și transferuri',
        rows: [
          ['Între conturi Nistru Banca', '0 MDL'],
          ['Facturi', 'plată în câteva secunde'],
          ['Plăți recurente', 'le programezi o singură dată'],
        ],
      },
    },
  },
  {
    id: 'rates',
    department: 'ACCOUNT',
    intent: 'ACCOUNT',
    confidence: 0.92,
    phrase: 'Care e cursul euro azi?',
    raw: 'care e cursul euro azi',
    normalized: 'Care e cursul euro azi?',
    test: /curs|euro|dolar|usd|ron|lei romanesti/,
    reply: 'Cursurile de azi, cumpărare / vânzare:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Curs valutar · MDL',
        rows: FX_BASE.map((f): [string, string] => [
          f.code,
          `${f.buy.toFixed(2)} / ${f.sell.toFixed(2)}`,
        ]),
      },
    },
  },
  {
    id: 'card',
    department: 'CARD',
    intent: 'CARD',
    confidence: 0.89,
    phrase: 'Cum fac rost de un card Nistru?',
    raw: 'cum fac rost de un card nistru',
    normalized: 'Cum fac rost de un card Nistru?',
    test: /card|карт/,
    reply: 'Cardul Nistru se emite online, în câteva minute:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Card Nistru · 0 MDL',
        rows: [
          ['Administrare', '0 MDL'],
          ['Cashback', 'local, instant'],
          ['Emitere', 'virtuală, imediat'],
        ],
        cta: 'Solicită card',
        ctaReply:
          'Cererea este înregistrată. Te ghidez pas cu pas, cu buletinul la îndemână.',
      },
    },
  },
];

export const DEMO_PHRASES: string[] = SCENARIOS.slice(0, 3).map((s) => s.phrase);

const RAW_API_URL = (import.meta.env.VITE_LARISA_API_URL ?? '').trim();
const API_BASE = RAW_API_URL.replace(/\/api\/larisa\/?$/, '').replace(/\/$/, '');

export const LARISA_CONFIG = {
  useMock: import.meta.env.VITE_LARISA_USE_MOCK === '1',
  apiBase: API_BASE,
};

function apiUrl(path: string): string {
  return `${LARISA_CONFIG.apiBase}${path}`;
}

function wsUrl(path: string): string {
  if (LARISA_CONFIG.apiBase) {
    return `${LARISA_CONFIG.apiBase.replace(/^http/, 'ws')}${path}`;
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}${path}`;
}

let currentSessionPromise: Promise<BackendSession> | null = null;
let currentSessionId: string | null = null;
const sessionListeners = new Set<(session: BackendSession) => void>();

export function onCustomerSessionReady(cb: (session: BackendSession) => void): () => void {
  sessionListeners.add(cb);
  return () => {
    sessionListeners.delete(cb);
  };
}

function notifySession(session: BackendSession): void {
  currentSessionId = session.id;
  sessionListeners.forEach((cb) => cb(session));
}

export async function ensureCustomerSession(forceNew = false): Promise<BackendSession> {
  if (forceNew) {
    currentSessionPromise = null;
    currentSessionId = null;
  }
  if (!currentSessionPromise) {
    currentSessionPromise = fetch(apiUrl('/api/sessions'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({}),
    })
      .then(async (res) => {
        if (!res.ok) {
          throw new LarisaApiError(`Session creation failed (${res.status})`, res.status);
        }
        const session = (await res.json()) as BackendSession;
        notifySession(session);
        return session;
      })
      .catch((err) => {
        currentSessionPromise = null;
        throw err;
      });
  }
  return currentSessionPromise;
}

/** Lists the signed-in customer's own chats, newest first. */
export async function listCustomerChats(): Promise<ChatListItem[]> {
  const res = await fetch(apiUrl('/api/customer/chats'), { credentials: 'include' });
  if (!res.ok) throw new LarisaApiError(await readErrorDetail(res), res.status);
  return (await res.json()) as ChatListItem[];
}

/** Deletes one of the customer's chats for good. Operators lose it too. */
export async function deleteCustomerChat(sessionId: string): Promise<void> {
  const res = await fetch(apiUrl(`/api/customer/chats/${sessionId}`), {
    method: 'DELETE',
    credentials: 'include',
  });
  if (!res.ok) throw new LarisaApiError(await readErrorDetail(res), res.status);
}

/** Reopens one of the customer's chats and makes it the chat that new messages go to. */
export async function openCustomerChat(sessionId: string): Promise<BackendSessionDetail> {
  const res = await fetch(apiUrl(`/api/customer/chats/${sessionId}/open`), {
    method: 'POST',
    credentials: 'include',
  });
  if (!res.ok) throw new LarisaApiError(await readErrorDetail(res), res.status);
  const detail = (await res.json()) as BackendSessionDetail;
  currentSessionPromise = Promise.resolve(detail);
  notifySession(detail);
  return detail;
}

export function resetCustomerSession(): void {
  currentSessionPromise = null;
  currentSessionId = null;
}

export function getActiveCustomerSessionId(): string | null {
  return currentSessionId;
}

export function makeDemoBlob(phrase: string): LarisaAudioBlob {
  const b = new Blob([new Uint8Array(1200)], { type: 'audio/webm' }) as LarisaAudioBlob;
  b.mockPhrase = phrase;
  b.isSyntheticDemo = true;
  return b;
}

export const LARISA_SYNC_CHANNEL = 'nistru-larisa-sync';

export interface LarisaSyncEvent {
  type: 'LARISA_NEW_INTERACTION';
  payload: LarisaResponse & {
    isVoice: boolean;
    timestamp: string;
  };
}

function broadcastLarisaInteraction(response: LarisaResponse, isVoice: boolean): void {
  if (typeof window === 'undefined' || typeof BroadcastChannel === 'undefined') return;
  try {
    const channel = new BroadcastChannel(LARISA_SYNC_CHANNEL);
    const event: LarisaSyncEvent = {
      type: 'LARISA_NEW_INTERACTION',
      payload: {
        ...response,
        isVoice,
        timestamp: new Date().toISOString(),
      },
    };
    channel.postMessage(event);
    channel.close();
  } catch {
    // Ignore BroadcastChannel errors in restricted contexts.
  }
}

function matchContextualAction(text: string, department?: string | null): LarisaAction | null {
  if (!department || department === 'FRAUD' || department === 'HUMAN' || department === 'NONE') {
    return null;
  }
  const clean = stripDia(text);
  // Do not show a "Solicită card" or "Card pierdut" card when closing, unblocking, already blocked, comparing, or broken
  if (
    department === 'CARD' &&
    (/inchid|rezili|anulez|nu.*folosesc|nu.*(merge|lucreaz|trece|functioneaz)|debloc|gratie|cvv|3d/.test(clean) ||
      (/(s-a blocat|sa blocat|e blocat|este blocat|card blocat|cardul blocat)/.test(clean) &&
        !/pierd|pater|poter|furat|furt|blochez/.test(clean)) ||
      (/debit/.test(clean) && /credit/.test(clean)))
  ) {
    return null;
  }
  const found = SCENARIOS.find((s) => s.department === department && s.test.test(clean));
  return found ? found.action : null;
}

function mapTurnResponse(turn: BackendTurnResponse, totalElapsedMs: number): LarisaResponse {
  const cm = turn.customer_message;
  const normalized = cm.normalized_text ?? cm.edited_text ?? cm.raw_text;
  const display = cm.edited_text ?? cm.normalized_text ?? cm.raw_text;
  const isAuto = cm.action === 'auto' && !turn.session.fraud_flag;
  const cardAction = isAuto ? matchContextualAction(`${display} ${normalized}`, cm.department) : null;
  const backendLatency = (cm.stt_ms ?? 0) + (cm.route_ms ?? 0);

  notifySession(turn.session);

  return {
    messageId: cm.id,
    sessionId: turn.session.id,
    session: turn.session,
    rawTranscript: display,
    normalizedText: normalized,
    intent: cm.department ?? turn.session.department ?? 'HUMAN',
    confidence: cm.probability ?? 0,
    allScores: cm.all_scores ?? null,
    routeAction: cm.action ?? null,
    fraudFlag: turn.session.fraud_flag,
    sttMs: cm.stt_ms ?? null,
    routeMs: cm.route_ms ?? null,
    reply: turn.ai_message ? turn.ai_message.raw_text : null,
    spokenTextEn: turn.spoken_text_en ?? null,
    audioUrl: (turn.ai_message as { audio_url?: string | null } | null)?.audio_url ?? null,
    action: cardAction,
    loginRequired: turn.login_required === true,
    bankingHint: turn.banking_hint ?? null,
    quickReplies: turn.quick_replies ?? [],
    sms: turn.sms ?? null,
    latencyMs: backendLatency > 0 ? backendLatency : totalElapsedMs,
  };
}

async function readErrorDetail(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: string };
    if (typeof data?.detail === 'string' && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // fall through
  }
  return `HTTP ${res.status}`;
}

export async function sendToLarisaBackend({
  audioBlob = null,
  text = '',
}: LarisaRequest = {}): Promise<LarisaResponse> {
  const response = LARISA_CONFIG.useMock
    ? await mockLarisaBackend({ audioBlob, text })
    : await realLarisaBackend({ audioBlob, text });
  broadcastLarisaInteraction(response, Boolean(audioBlob));
  return response;
}

async function postCustomerTurn(
  sessionId: string,
  { audioBlob, text }: LarisaRequest,
): Promise<Response> {
  if (audioBlob && !audioBlob.isSyntheticDemo) {
    const body = new FormData();
    const ext = audioBlob.type.includes('ogg')
      ? 'ogg'
      : audioBlob.type.includes('mp4')
        ? 'm4a'
        : audioBlob.type.includes('wav')
          ? 'wav'
          : 'webm';
    body.append('audio', audioBlob, `speech.${ext}`);
    if (audioBlob.spokenTranscript && audioBlob.spokenTranscript.trim()) {
      body.append('client_transcript', audioBlob.spokenTranscript.trim());
    }
    return fetch(apiUrl(`/api/sessions/${sessionId}/voice`), {
      method: 'POST',
      credentials: 'include',
      body,
    });
  }

  const finalText = (text || audioBlob?.mockPhrase || '').trim();
  return fetch(apiUrl(`/api/sessions/${sessionId}/text`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ text: finalText }),
  });
}

async function realLarisaBackend(req: LarisaRequest): Promise<LarisaResponse> {
  const t0 = performance.now();
  let session = await ensureCustomerSession();
  let res = await postCustomerTurn(session.id, req);

  if (res.status === 401 || res.status === 403 || res.status === 404 || res.status === 409) {
    session = await ensureCustomerSession(true);
    res = await postCustomerTurn(session.id, req);
  }

  if (!res.ok) {
    const detail = await readErrorDetail(res);
    throw new LarisaApiError(detail, res.status);
  }

  const turn = (await res.json()) as BackendTurnResponse;
  return mapTurnResponse(turn, Math.round(performance.now() - t0));
}

export interface TtsVoiceOption {
  id: string;
  label: string;
  note: string;
}

export async function fetchLarisaVoices(): Promise<TtsVoiceOption[]> {
  if (LARISA_CONFIG.useMock) return [];
  try {
    const res = await fetch(apiUrl('/api/tts/voices'), { credentials: 'include' });
    if (!res.ok) return [];
    const data = (await res.json()) as { voices?: TtsVoiceOption[] };
    return data.voices ?? [];
  } catch {
    return [];
  }
}

export async function synthesizeLarisaVoice(text: string, voice?: string): Promise<string | null> {
  const trimmed = text.trim();
  if (!trimmed || LARISA_CONFIG.useMock) return null;
  try {
    const res = await fetch(apiUrl('/api/tts'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ text: trimmed, voice: voice || undefined }),
    });
    if (!res.ok) return null;
    const blob = await res.blob();
    if (blob.size === 0) return null;
    return URL.createObjectURL(blob);
  } catch {
    return null;
  }
}

export async function editMessageTranscript(
  messageId: string,
  editedText: string,
): Promise<LarisaResponse> {
  const t0 = performance.now();
  const res = await fetch(apiUrl(`/api/messages/${messageId}/transcript`), {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ edited_text: editedText }),
  });
  if (!res.ok) {
    const detail = await readErrorDetail(res);
    throw new LarisaApiError(detail, res.status);
  }
  const turn = (await res.json()) as BackendTurnResponse;
  return mapTurnResponse(turn, Math.round(performance.now() - t0));
}

export function connectCustomerSocket(
  sessionId: string,
  onEvent: (payload: CustomerWsPayload) => void,
): () => void {
  if (LARISA_CONFIG.useMock) {
    return () => {};
  }
  return liveSocket<CustomerWsPayload>(`/ws/customer/${sessionId}`, onEvent);
}

/**
 * A WebSocket that reconnects by itself, for example after the server was restarted or the laptop slept.
 * onReconnect runs after every lost connection: messages sent meanwhile were missed and must be loaded again.
 */
function liveSocket<T>(path: string, onEvent: (payload: T) => void, onReconnect?: () => void): () => void {
  let ws: WebSocket | null = null;
  let timer = 0;
  let wait = 1000;
  let lost = false;
  let closed = false;

  const open = () => {
    ws = new WebSocket(wsUrl(path));
    ws.onopen = () => {
      wait = 1000;
      if (lost) onReconnect?.();
      lost = false;
    };
    ws.onmessage = (ev) => {
      try {
        onEvent(JSON.parse(ev.data) as T);
      } catch {
        // ignore malformed frames
      }
    };
    ws.onclose = () => {
      if (closed) return;
      lost = true;
      timer = window.setTimeout(open, wait);
      wait = Math.min(wait * 2, 8000);
    };
  };
  open();

  return () => {
    closed = true;
    window.clearTimeout(timer);
    ws?.close();
  };
}

/* Operator API client */

export interface CustomerAccount {
  id: string;
  name: string;
  email: string;
}

export async function getCustomer(): Promise<CustomerAccount | null> {
  try {
    const res = await fetch(apiUrl('/api/customer/me'), { credentials: 'include' });
    return res.ok ? ((await res.json()) as CustomerAccount | null) : null;
  } catch {
    return null;
  }
}

async function postCustomer(path: string, body: unknown): Promise<CustomerAccount> {
  const res = await fetch(apiUrl(path), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    if (res.status === 422) {
      throw new LarisaApiError('Verifică datele: emailul trebuie să fie valid, parola de cel puțin 8 caractere.', 422);
    }
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as CustomerAccount;
}

export const loginCustomer = (email: string, password: string) =>
  postCustomer('/api/customer/login', { email, password });

export const registerCustomer = (name: string, email: string, password: string) =>
  postCustomer('/api/customer/register', { name, email, password });

export interface BankCard {
  id: string;
  name: string;
  card_type: 'nistru' | 'nistru_gold';
  holder: string;
  number: string;
  expires: string;
  branch: string;
  status: 'preparing' | 'ready' | 'active' | 'blocked';
  daily_limit: number;
  max_limit: number;
  spent_today: number;
  online_enabled: boolean;
  atm_enabled: boolean;
}

export interface BankCredit {
  id: string;
  amount: number;
  months: number;
  rate: number;
  apr: number;
  fee: number;
  monthly_payment: number;
  income: number;
  dti: number;
  status: 'in_review' | 'approved' | 'rejected' | 'declined' | 'active' | 'closed';
  reason: string;
  paid_installments: number;
  next_due?: string;
  remaining_principal?: number;
  disbursed_at: string | null;
}

export interface BankDeposit {
  id: string;
  amount: number;
  months: 3 | 6 | 12;
  rate: number;
  status: 'active' | 'matured' | 'closed';
  paid_months: number;
  monthly_interest: number;
}

export interface BankTransaction {
  kind: string;
  currency: string;
  amount: number;
  balance_after: number;
  description: string;
  created_at: string;
}

export interface BankOverview {
  profile: { complete: boolean; phone: string | null; idnp: string | null; employment_status: string | null };
  account: { iban: string; balance: number; currency: string };
  transactions: BankTransaction[];
  cards: BankCard[];
  credits: BankCredit[];
  deposits: BankDeposit[];
  wallets: { currency: string; balance: number }[];
  limits: { branches: string[]; merchants: string[] };
}

export interface ScheduleRow {
  n: number;
  due: string;
  payment: number;
  principal: number;
  interest: number;
  balance: number;
  paid: boolean;
}

export interface EarlyQuote {
  principal: number;
  fee: number;
  total: number;
  fee_percent: number;
  paid_installments: number;
  months: number;
  balance: number;
  note: string;
}

export interface CreditApplication {
  amount: number;
  months: number;
  income: number;
  employment: 'salariat' | 'pensionar' | 'antreprenor' | 'fara_venit';
  obligations: number;
  purpose: 'consum' | 'renovare' | 'auto' | 'educatie' | 'altele';
}

async function bankRequest<T>(path: string, method: 'GET' | 'POST' | 'PUT' = 'POST', body?: unknown): Promise<T> {
  const res = await fetch(apiUrl(`/api/customer${path}`), {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    if (res.status === 422) throw new LarisaApiError('Verifică valorile introduse.', 422);
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as T;
}

export type OtpAction =
  | 'transfer'
  | 'credit_accept'
  | 'credit_close'
  | 'deposit_open'
  | 'card_activate'
  | 'card_limit'
  | 'exchange'
  | 'bill'
  | 'profile_phone';

export interface OtpGrant {
  id: string;
  code: string;
}

export interface OtpChallenge {
  id: string;
  phone: string;
  expires_minutes: number;
  sms: string;
}

export interface BillInfo {
  provider: string;
  provider_name: string;
  ref: string;
  period: string;
  due: number;
  holder: string;
  paid: boolean;
}

export interface ContractDoc {
  title: string;
  number: string;
  date: string;
  sections: { heading: string; lines: string[] }[];
  signed: string;
}

export interface StatementDoc {
  holder: string;
  iban: string;
  currency: string;
  date_from: string;
  date_to: string;
  opening: number;
  closing: number;
  credits: number;
  debits: number;
  rows: { amount: number; balance_after: number; description: string; created_at: string }[];
  generated_at: string;
}

export const FX_RATES: Record<string, { buy: number; sell: number }> = Object.fromEntries(
  FX_BASE.map((f) => [f.code, { buy: f.buy, sell: f.sell }]),
);

export interface CustomerProfile {
  name: string;
  email: string;
  complete: boolean;
  phone: string | null;
  idnp: string | null;
  birth_date: string | null;
  citizenship: string | null;
  id_doc: string | null;
  city: string | null;
  street: string | null;
  postal_code: string | null;
  employment_status: string | null;
  employer: string | null;
  position: string | null;
  lang: 'ro' | 'ru';
  notify_sms: boolean;
  notify_email: boolean;
}

export type ProfileDetails = Omit<CustomerProfile, 'email' | 'complete' | 'phone' | 'idnp'>;

export const bank = {
  profile: () => bankRequest<CustomerProfile>('/profile', 'GET'),
  updateProfile: (d: ProfileDetails) => bankRequest<CustomerProfile>('/profile', 'PUT', d),
  changePhone: (phone: string, otp: OtpGrant) => bankRequest<CustomerProfile>('/profile/phone', 'POST', { phone, otp }),
  changeEmail: (email: string, password: string) => bankRequest<CustomerProfile>('/profile/email', 'POST', { email, password }),
  changePassword: (current: string, next: string) => bankRequest<unknown>('/profile/password', 'POST', { current, new: next }),
  overview: () => bankRequest<BankOverview>('/bank', 'GET'),
  saveProfile: (phone: string, idnp: string) => bankRequest<unknown>('/profile', 'POST', { phone, idnp }),
  deposit: (amount: number) => bankRequest<unknown>('/account/deposit', 'POST', { amount }),
  startOtp: (action: OtpAction, params: Record<string, unknown>) => bankRequest<OtpChallenge>('/otp', 'POST', { action, params }),
  requestCard: (card_type: BankCard['card_type'], branch: string) =>
    bankRequest<unknown>('/cards', 'POST', { card_type, branch }),
  activateCard: (id: string, pin: string, otp: OtpGrant) => bankRequest<unknown>(`/cards/${id}/activate`, 'POST', { pin, otp }),
  blockCard: (id: string) => bankRequest<unknown>(`/cards/${id}/block`),
  unblockCard: (id: string) => bankRequest<unknown>(`/cards/${id}/unblock`),
  cardControls: (id: string, c: { daily_limit?: number; online?: boolean; atm?: boolean; otp?: OtpGrant }) =>
    bankRequest<unknown>(`/cards/${id}/controls`, 'POST', c),
  cardPay: (id: string, channel: 'pos' | 'online' | 'atm', merchant: string, amount: number) =>
    bankRequest<{ spent_today: number; daily_limit: number }>(`/cards/${id}/pay`, 'POST', { channel, merchant, amount }),
  applyCredit: (a: CreditApplication) => bankRequest<BankCredit>('/credits/apply', 'POST', a),
  acceptCredit: (id: string, otp: OtpGrant) => bankRequest<unknown>(`/credits/${id}/accept`, 'POST', { otp }),
  declineCredit: (id: string) => bankRequest<unknown>(`/credits/${id}/decline`),
  schedule: (id: string) => bankRequest<ScheduleRow[]>(`/credits/${id}/schedule`, 'GET'),
  payInstallment: (id: string) => bankRequest<unknown>(`/credits/${id}/pay-installment`),
  earlyQuote: (id: string) => bankRequest<EarlyQuote>(`/credits/${id}/early-quote`, 'GET'),
  closeCredit: (id: string, otp: OtpGrant) => bankRequest<EarlyQuote>(`/credits/${id}/close`, 'POST', { otp }),
  openDeposit: (amount: number, months: number, otp: OtpGrant) =>
    bankRequest<unknown>('/deposits', 'POST', { amount, months, otp }),
  depositInterest: (id: string) => bankRequest<unknown>(`/deposits/${id}/interest`),
  closeDeposit: (id: string) => bankRequest<unknown>(`/deposits/${id}/close`),
  transfer: (iban: string, amount: number, description: string, otp: OtpGrant) =>
    bankRequest<{ amount: number; fee: number; internal: boolean }>('/transfer', 'POST', { iban, amount, description, otp }),
  exchange: (sell: string, buy: string, amount: number, otp: OtpGrant) =>
    bankRequest<{ sold: number; from: string; received: number; to: string; rate: string }>('/exchange', 'POST', { sell, buy, amount, otp }),
  billLookup: (provider: string, ref: string) =>
    bankRequest<BillInfo>(`/bills/lookup?provider=${encodeURIComponent(provider)}&ref=${encodeURIComponent(ref)}`, 'GET'),
  billPay: (provider: string, ref: string, otp: OtpGrant) => bankRequest<BillInfo>('/bills/pay', 'POST', { provider, ref, otp }),
  contract: (kind: 'credit' | 'card' | 'deposit', id: string) => bankRequest<ContractDoc>(`/contracts/${kind}/${id}`, 'GET'),
  statement: (currency: string, from: string, to: string) =>
    bankRequest<StatementDoc>(`/statement?currency=${currency}&date_from=${from}&date_to=${to}`, 'GET'),
};

export async function logoutCustomer(): Promise<void> {
  await fetch(apiUrl('/api/customer/logout'), { method: 'POST', credentials: 'include' });
}

export async function operatorLogin(
  credentials: string | { email: string; password: string },
): Promise<{ status: string; email?: string }> {
  const payload =
    typeof credentials === 'string'
      ? { pin: credentials }
      : { email: credentials.email, password: credentials.password };
  const res = await fetch(apiUrl('/api/operator/login'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as { status: string; email?: string };
}

export async function operatorLogout(): Promise<void> {
  await fetch(apiUrl('/api/operator/logout'), {
    method: 'POST',
    credentials: 'include',
  });
}

/** With recentMinutes, only the current chats. Without, every chat. */
export async function operatorListSessions(recentMinutes?: number): Promise<BackendSession[]> {
  const query = recentMinutes ? `?recent_minutes=${recentMinutes}` : '';
  const res = await fetch(apiUrl(`/api/operator/sessions${query}`), {
    credentials: 'include',
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendSession[];
}

export interface HistoryFilters {
  q?: string;
  department?: string;
  status?: string;
  kind?: 'account' | 'anonymous';
  days?: number;
}

/** Every customer chat, searched and filtered by the server. */
export async function operatorHistory(filters: HistoryFilters): Promise<ChatListItem[]> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') params.set(key, String(value));
  }
  const res = await fetch(apiUrl(`/api/operator/history?${params.toString()}`), {
    credentials: 'include',
  });
  if (!res.ok) throw new LarisaApiError(await readErrorDetail(res), res.status);
  return (await res.json()) as ChatListItem[];
}

export async function operatorGetSession(sessionId: string): Promise<BackendSessionDetail> {
  const res = await fetch(apiUrl(`/api/operator/sessions/${sessionId}`), {
    credentials: 'include',
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendSessionDetail;
}

export async function operatorTakeover(sessionId: string): Promise<BackendSession> {
  const res = await fetch(apiUrl(`/api/operator/sessions/${sessionId}/takeover`), {
    method: 'POST',
    credentials: 'include',
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendSession;
}

export async function operatorRelease(sessionId: string): Promise<BackendSession> {
  const res = await fetch(apiUrl(`/api/operator/sessions/${sessionId}/release`), {
    method: 'POST',
    credentials: 'include',
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendSession;
}

export async function operatorResolve(sessionId: string): Promise<BackendSession> {
  const res = await fetch(apiUrl(`/api/operator/sessions/${sessionId}/resolve`), {
    method: 'POST',
    credentials: 'include',
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendSession;
}

/** The operator confirms a request: the bank does it and the customer is told in the chat. */
export async function operatorApproveRequest(requestId: string): Promise<BackendRequest> {
  const res = await fetch(apiUrl(`/api/operator/requests/${requestId}/approve`), {
    method: 'POST',
    credentials: 'include',
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendRequest;
}

/** The operator does not confirm a request. The reason, if any, is shown to the customer. */
export async function operatorRejectRequest(requestId: string, note?: string): Promise<BackendRequest> {
  const res = await fetch(apiUrl(`/api/operator/requests/${requestId}/reject`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ note: note?.trim() || null }),
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendRequest;
}

export async function operatorReply(sessionId: string, text: string): Promise<BackendMessage> {
  const res = await fetch(apiUrl(`/api/operator/sessions/${sessionId}/reply`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    throw new LarisaApiError(await readErrorDetail(res), res.status);
  }
  return (await res.json()) as BackendMessage;
}

export function connectOperatorSocket(
  onEvent: (payload: OperatorWsPayload) => void,
  onReconnect?: () => void,
): () => void {
  return liveSocket<OperatorWsPayload>('/ws/operator', onEvent, onReconnect);
}

async function mockLarisaBackend({ audioBlob, text = '' }: LarisaRequest): Promise<LarisaResponse> {
  const t0 = performance.now();
  await sleep(480 + Math.random() * 420);
  const spoken = audioBlob ? (audioBlob.mockPhrase || DEMO_PHRASES[0]) : text;
  const found =
    (audioBlob && SCENARIOS.find((s) => s.phrase === spoken)) ||
    SCENARIOS.find((s) => s.test.test(stripDia(spoken)));

  if (!found) {
    const t = spoken.trim();
    return {
      rawTranscript: t,
      normalizedText: t ? t.charAt(0).toUpperCase() + t.slice(1) : t,
      intent: 'HUMAN',
      confidence: 0.41,
      routeAction: 'human',
      reply:
        'Nu sunt sigură că te-am înțeles. Mă poți întreba despre credite, carduri, depozite, plăți sau cursul valutar.',
      action: null,
      latencyMs: Math.round(performance.now() - t0),
    };
  }

  const exact =
    Boolean(audioBlob) ||
    stripDia(spoken.trim().replace(/[?.!]+$/, '')) ===
      stripDia(found.phrase.replace(/[?.!]+$/, ''));

  return {
    rawTranscript: audioBlob ? found.raw : spoken,
    normalizedText: exact ? found.normalized : spoken.trim().replace(/^./, (c) => c.toUpperCase()),
    intent: found.intent,
    confidence: found.confidence,
    routeAction: 'auto',
    reply: found.reply,
    action: found.action,
    latencyMs: Math.round(performance.now() - t0),
  };
}
