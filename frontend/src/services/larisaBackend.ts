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
}

export interface LarisaRequest {
  audioBlob?: LarisaAudioBlob | null;
  text?: string;
}

export interface LarisaResponse {
  rawTranscript: string;
  normalizedText: string;
  intent: string;
  confidence: number;
  reply: string;
  action: LarisaAction | null;
  latencyMs: number;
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
    intent: 'BLOCARE_CARD',
    confidence: 0.97,
    phrase: 'Vreau să blochez cardul, l-am pierdut la piață',
    raw: 'vreu să blochez cardu l-am pierdut la piață',
    normalized: 'Doresc să blochez cardul, deoarece l-am pierdut.',
    test: /bloc|pierdut|pierd|furat|furt/,
    reply: 'Îmi pare rău! Dacă ți-ai pierdut cardul, blochează-l cât mai repede. Iată cum:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Card pierdut · pașii de urmat',
        rows: [
          ['1. Online Banking', 'Carduri → Blochează'],
          ['2. Linia băncii 24/7', 'număr demo'],
          ['3. Sucursala', 'cu buletinul'],
        ],
      },
    },
  },
  {
    id: 'credit',
    intent: 'CREDIT_FARA_ADEVERINTA',
    confidence: 0.93,
    phrase: 'Îmi trebuie un credit fără spravcă de salariu',
    raw: 'îmi trebuie un credit fără spravcă de salariu',
    normalized: 'Am nevoie de un credit fără adeverință de salariu.',
    test: /credit|imprumut|spravc|adeverin/,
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
        cta: 'Pregătește cererea (demo)',
        ctaReply:
          'Cererea demo este pregătită. În versiunea reală, ți-aș trimite documentele spre semnare digitală.',
      },
    },
  },
  {
    id: 'cash',
    intent: 'RETRAGERE_NUMERAR_FARA_COMISION',
    confidence: 0.91,
    phrase: 'Cum scot nalișca fără procente?',
    raw: 'cum scot nalișca fără procente',
    normalized: 'Cum pot retrage numerar fără comision?',
    test: /nalis|numerar|retrag|scot|comision|procent|bancomat/,
    reply: 'Retragi numerarul fără comision de la bancomatele Nistru Banca. Pe scurt:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Retragere numerar · tarife demo',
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
    intent: 'INFORMARE_DEPOZIT',
    confidence: 0.9,
    phrase: 'Ce dobândă am la Depozit Tezaur?',
    raw: 'ce dobândă am la depozit tezaur',
    normalized: 'Ce dobândă oferă Depozitul Tezaur?',
    test: /depozit|dobanda|economis|tezaur/,
    reply: 'Depozit Tezaur are dobânda de 7,25% pe an, plătită lunar:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Depozit Tezaur · ofertă demo',
        rows: [
          ['Dobândă', '7,25% / an'],
          ['Plata dobânzii', 'lunar'],
          ['Termen', '3 – 24 de luni'],
          ['Sumă minimă', '1 000 MDL'],
        ],
        cta: 'Deschide depozit (demo)',
        ctaReply: 'Perfect. În versiunea reală, depozitul s-ar deschide direct din Online Banking.',
      },
    },
  },
  {
    id: 'payments',
    intent: 'INFORMARE_PLATI',
    confidence: 0.9,
    phrase: 'Cât costă un transfer între conturi?',
    raw: 'cât costă un transfer între conturi',
    normalized: 'Care este costul unui transfer între conturi?',
    test: /plat|transfer|factur|recurent/,
    reply: 'Transferurile între conturile Nistru Banca costă 0 MDL. Pe scurt:',
    action: {
      type: 'SHOW_INFO',
      payload: {
        title: 'Plăți și transferuri · demo',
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
    intent: 'CURS_VALUTAR',
    confidence: 0.92,
    phrase: 'Care e cursul euro azi?',
    raw: 'care e cursul euro azi',
    normalized: 'Care este cursul valutar al euro astăzi?',
    test: /curs|euro|dolar|usd|ron|lei romanesti/,
    reply: 'Cursurile de azi (demo), cumpărare / vânzare:',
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
    intent: 'EMITERE_CARD',
    confidence: 0.89,
    phrase: 'Cum fac rost de un card Nistru?',
    raw: 'cum fac rost de un card nistru',
    normalized: 'Cum pot obține un card Nistru?',
    test: /card/,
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
        cta: 'Solicită card (demo)',
        ctaReply:
          'Cererea demo este înregistrată. În versiunea reală, te-aș ghida pas cu pas, cu buletinul la îndemână.',
      },
    },
  },
];

export const DEMO_PHRASES: string[] = SCENARIOS.slice(0, 3).map((s) => s.phrase);

/**
 * Backend integration switch:
 * Set VITE_LARISA_API_URL in .env (e.g. http://localhost:8000/api/larisa)
 * to route requests to the real local STT + normalization + decision-model API.
 * When empty/unset, the local mock fallback runs automatically.
 */
const LARISA_API_URL = (import.meta.env.VITE_LARISA_API_URL ?? '').trim();

export const LARISA_CONFIG = {
  useMock: LARISA_API_URL.length === 0,
  endpoint: LARISA_API_URL || '/api/larisa',
};

export function makeDemoBlob(phrase: string): LarisaAudioBlob {
  const b = new Blob([new Uint8Array(1200)], { type: 'audio/webm' }) as LarisaAudioBlob;
  b.mockPhrase = phrase;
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

async function realLarisaBackend({ audioBlob, text }: LarisaRequest): Promise<LarisaResponse> {
  const t0 = performance.now();
  const body = new FormData();
  if (audioBlob) {
    const ext = audioBlob.type.includes('ogg') ? 'ogg' : audioBlob.type.includes('mp4') ? 'm4a' : 'webm';
    body.append('audio', audioBlob, `speech.${ext}`);
  }
  if (text) {
    body.append('text', text);
  }
  const res = await fetch(LARISA_CONFIG.endpoint, { method: 'POST', body });
  if (!res.ok) {
    throw new Error(`Larisa backend: HTTP ${res.status}`);
  }
  const j = (await res.json()) as Partial<LarisaResponse>;
  return {
    rawTranscript: j.rawTranscript ?? text ?? '',
    normalizedText: j.normalizedText ?? j.rawTranscript ?? text ?? '',
    intent: j.intent ?? 'NECLAR',
    confidence: j.confidence ?? 0,
    reply: j.reply ?? '',
    action: j.action ?? null,
    latencyMs: j.latencyMs ?? Math.round(performance.now() - t0),
  };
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
      intent: 'NECLAR',
      confidence: 0.41,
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
    reply: found.reply,
    action: found.action,
    latencyMs: Math.round(performance.now() - t0),
  };
}
