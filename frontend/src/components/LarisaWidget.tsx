import { useEffect, useRef, useState } from 'react';
import {
  DEMO_PHRASES,
  getActiveCustomerSessionId,
  LARISA_CONFIG,
  makeDemoBlob,
  synthesizeLarisaVoice,
  type LarisaAction,
  type LarisaActionPayload,
  type BankingTab,
  type RouteAction,
  type LarisaAudioBlob,
} from '../services/larisaBackend';
import { convertBlobTo16kMonoWav } from '../utils/audioWav';
import { ChatHistoryPanel, ChatHistorySidebar } from './ChatHistoryPanel';
import { IClose, IExpand, IHistory, IMic, IPlus, IShrink, ISend, IStop, LarisaAvatar } from './Icons';

const PANEL_LABEL: Record<BankingTab, string> = {
  card_open: 'Deschide un card',
  credit_open: 'Cere un credit',
  credit_close: 'Închide un credit',
  deposit_open: 'Deschide un depozit',
  payment: 'Trimite bani',
  bill: 'Plătește factura',
  exchange: 'Schimbă valută',
};

export interface MessageMeta {
  backendId?: string;
  normalizedText?: string;
  department?: string;
  confidence?: number;
  allScores?: Record<string, number> | null;
  routeAction?: RouteAction | null;
  sttMs?: number | null;
  routeMs?: number | null;
}

export interface ChatMessage {
  id: number;
  role: 'user' | 'larisa' | 'operator' | 'system';
  voice?: boolean;
  text: string | null;
  spokenTextEn?: string | null;
  audioUrl?: string | null;
  action?: LarisaAction | null;
  loginPrompt?: boolean;
  panelTab?: BankingTab;
  quickReplies?: string[];
  /** A message shown as a text message on the customer's phone (a confirmation code). */
  sms?: boolean;
  meta?: MessageMeta;
}

function VolumeIcon({ muted = false, size = 15 }: { muted?: boolean; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M11 5 6 9H3v6h3l5 4V5Z" />
      {muted ? (
        <path d="m22 9-6 6M16 9l6 6" />
      ) : (
        <>
          <path d="M15.5 8.5a5 5 0 0 1 0 7" />
          <path d="M18.5 5.5a9 9 0 0 1 0 13" />
        </>
      )}
    </svg>
  );
}

interface BrowserSpeechRecognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onstart: (() => void) | null;
  onaudiostart: (() => void) | null;
  onend: (() => void) | null;
  onresult: ((ev: { results: ArrayLike<{ 0: { transcript: string }; isFinal?: boolean }> }) => void) | null;
  onerror: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => BrowserSpeechRecognition;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

function cleanTextForSpeech(raw: string): string {
  return raw
    .replace(/\s*\(surs[aă]:[^)]*\)/gi, '')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/\*\*/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function splitIntoSpeechChunks(text: string): string[] {
  const clean = text.trim();
  if (!clean) return [];
  const rawParts = clean
    .split(/(?<=[.!?])\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (rawParts.length <= 1) return [clean];

  // Keep the first chunk brisk (1 short sentence) for instant time-to-first-audio,
  // then group any tiny trailing fragments cleanly.
  const chunks: string[] = [];
  for (const part of rawParts) {
    if (chunks.length >= 1 && chunks[chunks.length - 1].length < 90 && chunks[chunks.length - 1].length + part.length < 220) {
      chunks[chunks.length - 1] = `${chunks[chunks.length - 1]} ${part}`;
    } else {
      chunks.push(part);
    }
  }
  return chunks;
}

export interface SendMessageInput {
  text?: string;
  voicePhrase?: string;
  audioBlob?: LarisaAudioBlob;
}

interface InfoCardProps {
  payload: LarisaActionPayload;
  onFollow: (text: string) => void;
}

function InfoCard({ payload, onFollow }: InfoCardProps) {
  const [done, setDone] = useState(false);

  return (
    <div className="acard">
      <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-ruby">
        {payload.title}
      </div>
      <dl className="text-[13px]">
        {payload.rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-3 border-b border-line py-1.5 last:border-0">
            <dt className="text-muted">{k}</dt>
            <dd className="f-mono text-right font-medium">{v}</dd>
          </div>
        ))}
      </dl>
      {payload.cta && (
        <button
          type="button"
          className="abtn mt-3"
          disabled={done}
          onClick={() => {
            setDone(true);
            if (payload.ctaReply) {
              onFollow(payload.ctaReply);
            }
          }}
        >
          {done ? 'Pregătit ✓' : payload.cta}
        </button>
      )}
    </div>
  );
}

interface BubbleProps {
  m: ChatMessage;
  busy: boolean;
  onFollow: (text: string) => void;
  onLogin?: () => void;
  onPanel?: (tab: BankingTab) => void;
  onEditTranscript?: (chatId: number, backendId: string, editedText: string) => Promise<void>;
  speakingId: number | null;
  onSpeakMessage?: (m: ChatMessage) => void;
  onStopSpeaking?: () => void;
  onNewChat?: () => void;
  onQuickReply?: (text: string) => void;
}

function Bubble({
  m,
  busy,
  onFollow,
  onLogin,
  onPanel,
  onEditTranscript,
  speakingId,
  onSpeakMessage,
  onStopSpeaking,
  onQuickReply,
}: BubbleProps) {
  const [showInspector, setShowInspector] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editDraft, setEditDraft] = useState(m.text ?? '');

  useEffect(() => {
    setEditDraft(m.text ?? '');
  }, [m.text]);

  if (m.role === 'system' && m.sms) {
    return (
      <div className="mx-auto max-w-[92%] rounded-2xl border border-ink/10 bg-ink px-4 py-3 text-left text-white shadow-md">
        <div className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-white/55">SMS · Nistru Banca</div>
        <div className="mt-1 text-[13.5px] leading-snug">{m.text}</div>
      </div>
    );
  }

  if (m.role === 'system') {
    return (
      <div className="rounded-xl border border-line bg-warm px-3 py-2 text-center text-[12px] font-medium text-muted">
        {m.text}
      </div>
    );
  }

  if (m.role === 'user') {
    const meta = m.meta;
    const sortedScores = meta?.allScores
      ? Object.entries(meta.allScores).sort((a, b) => b[1] - a[1])
      : [];

    const submitEdit = async () => {
      const next = editDraft.trim();
      if (!next || !meta?.backendId || !onEditTranscript) return;
      setEditing(false);
      await onEditTranscript(m.id, meta.backendId, next);
    };

    return (
      <div className="flex flex-col items-end">
        <div className="msg u" style={{ maxWidth: '86%' }}>
          {m.voice && (
            <span className="mr-1.5 inline-block align-[-2px] opacity-80">
              <IMic size={14} />
            </span>
          )}
          {m.text == null ? (
            <span className="dots">
              <span />
              <span />
              <span />
            </span>
          ) : (
            m.text
          )}
        </div>

        {meta?.department && m.text != null && (
          <div className="mt-1 flex max-w-[88%] flex-wrap items-center justify-end gap-1.5 text-[11px] text-muted">
            <span
              className={`f-mono rounded px-1.5 py-0.5 font-semibold ${
                meta.department === 'FRAUD'
                  ? 'bg-ruby text-white'
                  : meta.routeAction === 'human'
                    ? 'bg-amber-100 text-amber-900'
                    : 'bg-warm text-ink'
              }`}
            >
              {meta.department} · {Math.round((meta.confidence ?? 0) * 100)}%
            </span>
            {sortedScores.length > 0 && (
              <button
                type="button"
                onClick={() => setShowInspector((v) => !v)}
                className="underline decoration-line hover:text-ruby"
              >
                {showInspector ? 'Ascunde' : 'Detalii'}
              </button>
            )}
            {meta.backendId && onEditTranscript && (
              <button
                type="button"
                disabled={busy}
                onClick={() => setEditing((v) => !v)}
                className="underline decoration-line hover:text-ruby disabled:opacity-40"
              >
                Corectează
              </button>
            )}
          </div>
        )}

        {editing && meta?.backendId && (
          <div className="mt-1.5 flex w-[88%] items-center gap-1.5 rounded-xl border border-line bg-warm p-1.5">
            <input
              value={editDraft}
              onChange={(e) => setEditDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void submitEdit();
                if (e.key === 'Escape') setEditing(false);
              }}
              className="min-w-0 flex-1 rounded-lg bg-white px-2.5 py-1 text-[12.5px] outline-none ring-1 ring-line focus:ring-ruby"
              aria-label="Corectează transcrierea"
            />
            <button
              type="button"
              onClick={() => void submitEdit()}
              disabled={!editDraft.trim() || busy}
              className="rounded-lg bg-ruby px-2.5 py-1 text-[11.5px] font-bold text-white disabled:opacity-40"
            >
              Salvează
            </button>
          </div>
        )}

        {showInspector && meta && (
          <div className="mt-1.5 w-[88%] rounded-xl border border-line bg-warm p-2.5 text-[11.5px]">
            {meta.normalizedText && (
              <div className="mb-1.5 border-b border-line pb-1.5">
                <span className="font-semibold text-muted">Normalizat: </span>
                <span className="f-mono text-ink">{meta.normalizedText}</span>
              </div>
            )}
            <div className="mb-1.5 flex flex-wrap gap-2 text-[11px] text-muted">
              <span>Acțiune: <b className="text-ink">{meta.routeAction ?? 'auto'}</b></span>
              {meta.sttMs != null && <span>STT: <b className="f-mono text-ink">{meta.sttMs} ms</b></span>}
              {meta.routeMs != null && <span>Route: <b className="f-mono text-ink">{meta.routeMs} ms</b></span>}
            </div>
            {sortedScores.length > 0 && (
              <div className="space-y-1">
                {sortedScores.slice(0, 4).map(([dept, score]) => (
                  <div key={dept} className="flex items-center justify-between gap-2">
                    <span className="f-mono text-[11px]">{dept}</span>
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-line">
                      <div
                        className="h-full bg-ruby"
                        style={{ width: `${Math.max(3, Math.round(score * 100))}%` }}
                      />
                    </div>
                    <span className="f-mono w-9 text-right text-[11px]">{Math.round(score * 100)}%</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  if (m.role === 'operator') {
    return (
      <div className="flex items-start gap-2">
        <div className="grid h-7 w-7 flex-none place-items-center rounded-full bg-ink text-[11px] font-bold text-white">
          OP
        </div>
        <div className="min-w-0 max-w-[86%]">
          <div className="mb-0.5 text-[10.5px] font-bold uppercase tracking-wider text-ruby">
            Operator uman · Nistru Banca
          </div>
          <div className="msg l border border-ruby/25 bg-warm">{m.text}</div>
          {onQuickReply && m.quickReplies && m.quickReplies.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Răspunsuri rapide">
              {m.quickReplies.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={busy}
                  onClick={() => onQuickReply(q)}
                  className="rounded-full border border-ruby/40 bg-white px-3 py-1.5 text-[12.5px] font-semibold text-ruby transition hover:bg-ruby hover:text-white disabled:opacity-40"
                >
                  {q}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  const isThisSpeaking = speakingId === m.id;
  return (
    <div className="flex items-start gap-2">
      <LarisaAvatar size={28} />
      <div className="min-w-0 max-w-[86%]">
        <div className="msg l">{m.text}</div>
        {m.text && onSpeakMessage && (
          <div className="mt-1 flex items-center gap-2 pl-1">
            <button
              type="button"
              onClick={() => (isThisSpeaking ? onStopSpeaking?.() : onSpeakMessage(m))}
              className={`inline-flex items-center gap-1 text-[11px] font-medium transition ${
                isThisSpeaking ? 'text-ruby' : 'text-muted hover:text-ruby'
              }`}
              aria-label={isThisSpeaking ? 'Oprește redarea vocală' : 'Ascultă răspunsul'}
            >
              <VolumeIcon muted={isThisSpeaking} size={12} />
              <span>{isThisSpeaking ? 'Oprește' : 'Ascultă'}</span>
            </button>
          </div>
        )}
        {m.action?.payload && <InfoCard payload={m.action.payload} onFollow={onFollow} />}
        {m.loginPrompt && onLogin && (
          <button type="button" className="btn btn-ruby mt-2 !px-4 !py-2 !text-[13px]" onClick={onLogin}>
            Autentificare / Cont nou
          </button>
        )}
        {m.panelTab && onPanel && (
          <button
            type="button"
            className="btn btn-ruby mt-2 !px-4 !py-2 !text-[13px]"
            onClick={() => onPanel(m.panelTab!)}
          >
            {PANEL_LABEL[m.panelTab]}
          </button>
        )}
        {onQuickReply && m.quickReplies && m.quickReplies.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Răspunsuri rapide">
            {m.quickReplies.map((q) => (
              <button
                key={q}
                type="button"
                disabled={busy}
                onClick={() => onQuickReply(q)}
                className="rounded-full border border-ruby/40 bg-white px-3 py-1.5 text-[12.5px] font-semibold text-ruby transition hover:bg-ruby hover:text-white disabled:opacity-40"
              >
                {q}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

interface ChipListProps {
  onPick: (phrase: string) => void;
  disabled: boolean;
  row?: boolean;
}

function ChipList({ onPick, disabled, row = false }: ChipListProps) {
  return (
    <div
      className={
        row ? 'noscroll flex gap-2 overflow-x-auto px-3 pb-2' : 'flex flex-col items-start gap-2 pl-9'
      }
    >
      {DEMO_PHRASES.map((p) => (
        <button
          key={p}
          type="button"
          className="chip"
          style={row ? { flex: 'none', maxWidth: 260 } : undefined}
          disabled={disabled}
          onClick={() => onPick(p)}
        >
          <span className="text-ruby">
            <IMic size={14} />
          </span>
          <span>{p}</span>
        </button>
      ))}
    </div>
  );
}

interface LarisaWidgetProps {
  open: boolean;
  setOpen: (open: boolean) => void;
  messages: ChatMessage[];
  busy: boolean;
  humanMode?: boolean;
  /** The name the operator sees for this conversation, for example "Client #737C". */
  clientName?: string | null;
  onSend: (input: SendMessageInput) => Promise<void>;
  onFollow: (text: string) => void;
  onLogin?: () => void;
  onPanel?: (tab: BankingTab) => void;
  onEditTranscript?: (chatId: number, backendId: string, editedText: string) => Promise<void>;
  onNewChat?: () => void;
  /** True for a customer with an account. Only they get the new-chat and history buttons. */
  signedIn?: boolean;
  onOpenChat?: (sessionId: string) => Promise<void>;
  onDeleteChat?: (sessionId: string) => Promise<void>;
}

export function LarisaWidget({
  open,
  setOpen,
  messages,
  busy,
  humanMode = false,
  onSend,
  onFollow,
  onLogin,
  onPanel,
  onEditTranscript,
  onNewChat,
  signedIn = false,
  onOpenChat,
  onDeleteChat,
}: LarisaWidgetProps) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);

  useEffect(() => {
    if (!fullscreen) return undefined;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setFullscreen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [fullscreen]);
  const [mic, setMic] = useState<'idle' | 'connecting' | 'listening' | 'processing'>('idle');
  const [draft, setDraft] = useState('');
  const [secs, setSecs] = useState(0);
  const [voiceAgentMode, setVoiceAgentMode] = useState(false);
  const [voiceMuted, setVoiceMuted] = useState(false);
  const [speakingId, setSpeakingId] = useState<number | null>(null);
  const [liveInterim, setLiveInterim] = useState('');
  const [micLevel, setMicLevel] = useState(0);

  const micCount = useRef(0);
  const endRef = useRef<HTMLDivElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const cancelledRef = useRef(false);
  const activeAudioRef = useRef<HTMLAudioElement | null>(null);
  const activeAudioUrlRef = useRef<string | null>(null);
  const speakSeqRef = useRef<number>(0);
  const lastSpokenIdRef = useRef<number>(0);
  const speechRecRef = useRef<BrowserSpeechRecognition | null>(null);
  const liveTranscriptRef = useRef<string>('');
  const silenceTimerRef = useRef<number | null>(null);
  const lastVoiceActivityRef = useRef<number>(0);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const voiceAgentModeRef = useRef(false);
  const voiceMutedRef = useRef(false);
  const micRef = useRef(mic);

  voiceAgentModeRef.current = voiceAgentMode;
  voiceMutedRef.current = voiceMuted;
  micRef.current = mic;

  const ui =
    mic === 'connecting'
      ? 'connecting'
      : mic === 'listening'
        ? 'listening'
        : busy || mic === 'processing'
          ? 'processing'
          : 'idle';
  const isSpeaking = speakingId !== null;

  const clearSilenceTimer = () => {
    if (silenceTimerRef.current !== null) {
      window.clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
  };

  const stopMeter = () => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    setMicLevel(0);
  };

  const stopSpeaking = () => {
    speakSeqRef.current += 1;
    if (activeAudioRef.current) {
      activeAudioRef.current.pause();
      activeAudioRef.current.currentTime = 0;
      activeAudioRef.current = null;
    }
    if (activeAudioUrlRef.current) {
      URL.revokeObjectURL(activeAudioUrlRef.current);
      activeAudioUrlRef.current = null;
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setSpeakingId(null);
  };

  const speakMessage = (msg: ChatMessage, onFinished?: () => void) => {
    const clean = msg.text ? cleanTextForSpeech(msg.text) : '';
    if ((!clean && !msg.audioUrl) || voiceMutedRef.current) {
      onFinished?.();
      return;
    }
    stopSpeaking();
    const mySeq = speakSeqRef.current;
    setSpeakingId(msg.id);

    const finish = () => {
      if (activeAudioUrlRef.current) {
        URL.revokeObjectURL(activeAudioUrlRef.current);
        activeAudioUrlRef.current = null;
      }
      setSpeakingId((cur) => (cur === msg.id ? null : cur));
      if (speakSeqRef.current === mySeq) {
        onFinished?.();
      }
    };

    const playAudioUrl = (url: string, revokeOnEnd: boolean) => {
      if (speakSeqRef.current !== mySeq) {
        if (revokeOnEnd) URL.revokeObjectURL(url);
        return;
      }
      if (revokeOnEnd) activeAudioUrlRef.current = url;
      const audio = new Audio(url);
      activeAudioRef.current = audio;
      audio.onended = () => {
        activeAudioRef.current = null;
        finish();
      };
      audio.onerror = () => {
        activeAudioRef.current = null;
        finish();
      };
      void audio.play().catch(() => {
        activeAudioRef.current = null;
        finish();
      });
    };

    // 1. Pre-attached backend audio URL
    if (msg.audioUrl) {
      playAudioUrl(msg.audioUrl, false);
      return;
    }

    // 2. Strictly local Romanian female neural TTS via FastAPI POST /api/tts (ro_RO-raluca-high.onnx).
    // Never falls back to browser speechSynthesis (which uses English voices on Windows).
    const speechChunks = splitIntoSpeechChunks(clean);
    if (speechChunks.length === 0) {
      finish();
      return;
    }

    const fetchRomanianChunk = async (chunkText: string): Promise<string | null> => {
      const first = await synthesizeLarisaVoice(chunkText, 'raluca');
      if (first) return first;
      await new Promise<void>((r) => window.setTimeout(r, 250));
      return synthesizeLarisaVoice(chunkText, 'raluca');
    };

    const pendingPromises: Array<Promise<string | null> | null> = speechChunks.map(() => null);
    const ensureFetch = (idx: number): Promise<string | null> => {
      if (!pendingPromises[idx]) {
        pendingPromises[idx] = fetchRomanianChunk(speechChunks[idx]);
      }
      return pendingPromises[idx]!;
    };

    const playChunkAt = (idx: number) => {
      if (speakSeqRef.current !== mySeq) return;
      if (idx >= speechChunks.length) {
        finish();
        return;
      }

      // Kick off prefetch for the next sentence while this one resolves/plays
      const currentPromise = ensureFetch(idx);
      if (idx + 1 < speechChunks.length) {
        void ensureFetch(idx + 1);
      }

      void currentPromise.then((objectUrl) => {
        if (speakSeqRef.current !== mySeq) {
          if (objectUrl) URL.revokeObjectURL(objectUrl);
          return;
        }
        if (!objectUrl) {
          finish();
          return;
        }

        if (activeAudioUrlRef.current) {
          URL.revokeObjectURL(activeAudioUrlRef.current);
        }
        activeAudioUrlRef.current = objectUrl;
        const audio = new Audio(objectUrl);
        activeAudioRef.current = audio;
        audio.onended = () => {
          activeAudioRef.current = null;
          URL.revokeObjectURL(objectUrl);
          if (activeAudioUrlRef.current === objectUrl) {
            activeAudioUrlRef.current = null;
          }
          playChunkAt(idx + 1);
        };
        audio.onerror = () => {
          activeAudioRef.current = null;
          URL.revokeObjectURL(objectUrl);
          if (activeAudioUrlRef.current === objectUrl) {
            activeAudioUrlRef.current = null;
          }
          playChunkAt(idx + 1);
        };
        void audio.play().catch(() => {
          activeAudioRef.current = null;
          URL.revokeObjectURL(objectUrl);
          if (activeAudioUrlRef.current === objectUrl) {
            activeAudioUrlRef.current = null;
          }
          finish();
        });
      });
    };

    playChunkAt(0);
  };

  const stopSpeechRecognitionAsync = (): Promise<void> => {
    const rec = speechRecRef.current;
    speechRecRef.current = null;
    if (!rec) return Promise.resolve();
    return new Promise<void>((resolve) => {
      let settled = false;
      const done = () => {
        if (!settled) {
          settled = true;
          resolve();
        }
      };
      const fallbackTimer = window.setTimeout(done, 320);
      rec.onend = () => {
        window.clearTimeout(fallbackTimer);
        done();
      };
      try {
        rec.stop();
      } catch {
        window.clearTimeout(fallbackTimer);
        done();
      }
    });
  };

  const stopStreamTracks = () => {
    clearSilenceTimer();
    stopMeter();
    if (speechRecRef.current) {
      try {
        speechRecRef.current.onend = null;
        speechRecRef.current.stop();
      } catch {
        // ignore
      }
      speechRecRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const beginListening = async () => {
    if (micRef.current !== 'idle' || busy) return;
    stopSpeaking();
    cancelledRef.current = false;
    setLiveInterim('');
    liveTranscriptRef.current = '';
    setMic('connecting');

    const ok = await startRealCapture();
    if (cancelledRef.current) {
      setMic('idle');
      return;
    }
    if (!ok) {
      setMic('idle');
      onFollow(
        'Microfonul nu este disponibil sau permisiunea a fost refuzată în browser. Poți scrie mesajul sau alege un exemplu.',
      );
      return;
    }
    setMic('listening');
  };

  const finishListeningAndSend = async () => {
    if (micRef.current !== 'listening' && micRef.current !== 'connecting') return;
    clearSilenceTimer();
    const fallbackPhrase = DEMO_PHRASES[micCount.current++ % DEMO_PHRASES.length];
    setMic('processing');
    const audioBlob = await stopCaptureAndBuildBlob(fallbackPhrase);
    setLiveInterim('');
    if (audioBlob) {
      await onSend({ audioBlob });
    } else if (!voiceAgentModeRef.current) {
      onFollow('Înregistrarea a fost prea scurtă. Încearcă din nou sau scrie mesajul.');
    }
    setMic('idle');
  };

  const toggleVoiceAgentMode = () => {
    if (voiceAgentMode) {
      // Exit Voice Mode cleanly
      cancelledRef.current = true;
      stopSpeaking();
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.onstop = null;
        mediaRecorderRef.current.stop();
      }
      mediaRecorderRef.current = null;
      stopStreamTracks();
      setMic('idle');
      setLiveInterim('');
      setVoiceAgentMode(false);
    } else {
      // Enter ChatGPT-style Voice Mode and warm up mic immediately
      const latestId = messages.length > 0 ? messages[messages.length - 1].id : 0;
      lastSpokenIdRef.current = latestId;
      setVoiceMuted(false);
      setVoiceAgentMode(true);
      window.setTimeout(() => {
        if (voiceAgentModeRef.current && micRef.current === 'idle') {
          void beginListening();
        }
      }, 120);
    }
  };

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, busy, ui, open]);

  useEffect(() => {
    if (mic !== 'listening') return undefined;
    setSecs(0);
    const t = window.setInterval(() => setSecs((s) => s + 1), 1000);
    return () => window.clearInterval(t);
  }, [mic]);

  useEffect(() => {
    return () => {
      cancelledRef.current = true;
      stopSpeaking();
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
      mediaRecorderRef.current = null;
      stopStreamTracks();
    };
  }, []);

  useEffect(() => {
    if (!voiceAgentMode || !open) return;
    const latest = messages[messages.length - 1];
    if (!latest || latest.id <= lastSpokenIdRef.current) return;
    if (latest.role === 'larisa' && (latest.text || latest.audioUrl)) {
      lastSpokenIdRef.current = latest.id;
      speakMessage(latest, () => {
        // Hands-free back-and-forth loop: resume listening automatically after Larisa finishes speaking
        if (voiceAgentModeRef.current && !voiceMutedRef.current && micRef.current === 'idle') {
          window.setTimeout(() => {
            if (voiceAgentModeRef.current && !voiceMutedRef.current && micRef.current === 'idle') {
              void beginListening();
            }
          }, 300);
        }
      });
    }
  }, [messages, voiceAgentMode, open]);

  const startRealCapture = async (): Promise<boolean> => {
    chunksRef.current = [];
    if (
      typeof navigator === 'undefined' ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === 'undefined'
    ) {
      return LARISA_CONFIG.useMock;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (cancelledRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return false;
      }
      streamRef.current = stream;

      // Live microphone volume analyser for the glowing ChatGPT-style orb
      if (typeof window !== 'undefined' && window.AudioContext) {
        try {
          const ctx = new window.AudioContext();
          audioCtxRef.current = ctx;
          const src = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 256;
          src.connect(analyser);
          const buf = new Uint8Array(analyser.frequencyBinCount);
          const tick = () => {
            analyser.getByteTimeDomainData(buf);
            let sumSq = 0;
            for (let i = 0; i < buf.length; i += 1) {
              const v = (buf[i] - 128) / 128;
              sumSq += v * v;
            }
            const rms = Math.sqrt(sumSq / buf.length);
            if (rms > 0.015) {
              lastVoiceActivityRef.current = performance.now();
            }
            setMicLevel(Math.min(1, rms * 4.2));
            rafRef.current = requestAnimationFrame(tick);
          };
          tick();
        } catch {
          // ignore analyser error
        }
      }

      const preferredTypes = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus'];
      const mimeType = preferredTypes.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (evt) => {
        if (evt.data.size > 0) {
          chunksRef.current.push(evt.data);
        }
      };
      recorder.start(100);

      // Start SpeechRecognition AND wait for its audio pipeline warmup (onaudiostart/onstart)
      // before telling the user "Ascult..." — prevents clipping the first 2 spoken words!
      liveTranscriptRef.current = '';
      const RecCtor = getSpeechRecognitionCtor();
      if (RecCtor) {
        await new Promise<void>((resolveReady) => {
          let settled = false;
          const ready = () => {
            if (!settled) {
              settled = true;
              resolveReady();
            }
          };
          const warmupTimeout = window.setTimeout(ready, 450);

          try {
            const rec = new RecCtor();
            rec.lang = 'ro-RO';
            rec.continuous = true;
            rec.interimResults = true;
            rec.onstart = () => {
              window.clearTimeout(warmupTimeout);
              window.setTimeout(ready, 80);
            };
            rec.onaudiostart = () => {
              window.clearTimeout(warmupTimeout);
              ready();
            };
            rec.onend = null;
            rec.onresult = (ev) => {
              const parts: string[] = [];
              for (let i = 0; i < ev.results.length; i += 1) {
                const t = ev.results[i]?.[0]?.transcript?.trim();
                if (t) parts.push(t);
              }
              const joined = parts.join(' ').trim();
              liveTranscriptRef.current = joined;
              setLiveInterim(joined);

              // In ChatGPT-style Voice Mode, wait for 3.2s of real silence (ignoring "ăăă..." filler sounds)
              if (voiceAgentModeRef.current && joined.length > 0 && micRef.current === 'listening') {
                lastVoiceActivityRef.current = performance.now();
                const scheduleAutoSend = () => {
                  clearSilenceTimer();
                  silenceTimerRef.current = window.setTimeout(() => {
                    if (!voiceAgentModeRef.current || micRef.current !== 'listening') return;
                    const silentFor = performance.now() - lastVoiceActivityRef.current;
                    if (silentFor < 3000) {
                      scheduleAutoSend();
                    } else {
                      void finishListeningAndSend();
                    }
                  }, 3200);
                };
                scheduleAutoSend();
              }
            };
            rec.onerror = () => {
              window.clearTimeout(warmupTimeout);
              ready();
            };
            rec.start();
            speechRecRef.current = rec;
          } catch {
            window.clearTimeout(warmupTimeout);
            speechRecRef.current = null;
            ready();
          }
        });
      }
      return true;
    } catch {
      mediaRecorderRef.current = null;
      stopStreamTracks();
      return LARISA_CONFIG.useMock;
    }
  };

  const stopCaptureAndBuildBlob = async (fallbackPhrase: string): Promise<LarisaAudioBlob | null> => {
    const recorder = mediaRecorderRef.current;
    mediaRecorderRef.current = null;

    // Wait briefly for SpeechRecognition to flush the final words before reading liveTranscriptRef
    await stopSpeechRecognitionAsync();

    if (!recorder || recorder.state === 'inactive') {
      stopStreamTracks();
      return LARISA_CONFIG.useMock ? makeDemoBlob(fallbackPhrase) : null;
    }

    return new Promise<LarisaAudioBlob | null>((resolve) => {
      recorder.onstop = () => {
        const mime = recorder.mimeType || 'audio/webm';
        const recorded = new Blob(chunksRef.current, { type: mime }) as LarisaAudioBlob;
        chunksRef.current = [];
        stopStreamTracks();

        if (recorded.size === 0) {
          resolve(LARISA_CONFIG.useMock ? makeDemoBlob(fallbackPhrase) : null);
          return;
        }
        void convertBlobTo16kMonoWav(recorded).then((wavBlob) => {
          const out = wavBlob as LarisaAudioBlob;
          const captured = liveTranscriptRef.current.trim();
          if (captured) {
            out.spokenTranscript = captured;
          }
          if (LARISA_CONFIG.useMock) {
            out.mockPhrase = captured || fallbackPhrase;
          }
          resolve(out);
        });
      };
      recorder.stop();
    });
  };

  const toggleMic = async () => {
    if (ui === 'processing') return;
    if (mic === 'idle') {
      await beginListening();
      return;
    }
    await finishListeningAndSend();
  };

  const handleOrbTap = () => {
    if (isSpeaking) {
      // Tap orb to interrupt Larisa and start talking right away
      stopSpeaking();
      void beginListening();
      return;
    }
    if (mic === 'listening') {
      void finishListeningAndSend();
      return;
    }
    if (mic === 'idle' && !busy) {
      void beginListening();
    }
  };

  const handleClose = () => {
    stopSpeaking();
    setVoiceAgentMode(false);
    if (mic === 'listening' || mic === 'connecting') {
      cancelledRef.current = true;
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.onstop = null;
        mediaRecorderRef.current.stop();
      }
      mediaRecorderRef.current = null;
      stopStreamTracks();
      setMic('idle');
    }
    setOpen(false);
  };

  const sendText = () => {
    const t = draft.trim();
    if (!t || busy || ui !== 'idle') return;
    setDraft('');
    void onSend({ text: t });
  };

  const bars = Array.from({ length: 26 });

  if (!open) {
    return (
      <button
        type="button"
        className="launcher fixed bottom-4 right-4 z-[58] sm:bottom-5 sm:right-5"
        onClick={() => setOpen(true)}
        aria-label="Deschide asistentul Larisa"
      >
        <LarisaAvatar size={38} /> Întreabă-o pe Larisa
      </button>
    );
  }

  const last = messages[messages.length - 1];
  // The SMS bubble is not part of the talk: the buttons stay on Larisa's last message.
  const lastChatMessage = [...messages].reverse().find((x) => !x.sms) ?? last;
  const latestLarisaMsg = [...messages].reverse().find((m) => m.role === 'larisa') ?? null;
  const orbState = isSpeaking
    ? 'speaking'
    : ui === 'processing'
      ? 'processing'
      : ui === 'listening'
        ? 'listening'
        : 'idle';
  const orbScale = ui === 'listening' ? 1 + micLevel * 0.22 : 1;

  return (
    <div
      className={
        fullscreen
          ? 'widget widget-full fixed inset-0 z-[58] h-screen w-screen'
          : 'widget fixed bottom-3 right-3 z-[58] h-[min(660px,calc(100vh-6rem))] w-[calc(100vw-1.5rem)] sm:bottom-5 sm:right-5 sm:w-[410px]'
      }
      role="dialog"
      aria-label="Larisa, asistent bancar"
    >
      <div className="w-head">
        <LarisaAvatar size={fullscreen ? 44 : 38} />
        <div className="min-w-0 flex-1">
          <div className="f-head truncate text-[19px] font-bold leading-tight">Larisa</div>
        </div>
        {signedIn && !fullscreen && onNewChat && (
          <button
            type="button"
            disabled={ui !== 'idle' || messages.length <= 1}
            onClick={() => {
              setHistoryOpen(false);
              onNewChat();
            }}
            className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-white/25 text-white/90 transition hover:bg-white/15 disabled:opacity-35"
            title="Conversație nouă"
            aria-label="Conversație nouă"
          >
            <IPlus size={16} />
          </button>
        )}
        {signedIn && !fullscreen && onOpenChat && (
          <button
            type="button"
            disabled={ui !== 'idle'}
            onClick={() => setHistoryOpen((v) => !v)}
            aria-pressed={historyOpen}
            className={`grid h-8 w-8 shrink-0 place-items-center rounded-full border border-white/25 text-white/90 transition hover:bg-white/15 disabled:opacity-35 ${
              historyOpen ? 'bg-white/20' : ''
            }`}
            title="Conversațiile mele"
            aria-label="Conversațiile mele"
          >
            <IHistory size={16} />
          </button>
        )}
        <button
          type="button"
          onClick={toggleVoiceAgentMode}
          aria-pressed={voiceAgentMode}
          title={
            voiceAgentMode
              ? 'Înapoi la conversația text'
              : 'Activează Mod Vocal (conversație live cu Larisa)'
          }
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1.5 text-[12px] font-bold transition ${
            voiceAgentMode
              ? 'border-white/30 bg-white/15 text-white hover:bg-white/25'
              : 'border-[#FF1F3D] bg-[#D90429] text-white shadow-[0_0_16px_rgba(255,31,61,0.45)] hover:bg-[#FF1F3D]'
          }`}
        >
          <VolumeIcon muted={false} size={14} />
          <span>{voiceAgentMode ? 'Chat text' : 'Mod Vocal'}</span>
        </button>
        <button
          type="button"
          onClick={() => setFullscreen((v) => !v)}
          className="shrink-0 rounded-full p-1.5 text-white/70 hover:text-white"
          title={fullscreen ? 'Ieși din ecran complet (Esc)' : 'Ecran complet'}
          aria-label={fullscreen ? 'Ieși din ecran complet' : 'Ecran complet'}
        >
          {fullscreen ? <IShrink size={17} /> : <IExpand size={17} />}
        </button>
        <button
          type="button"
          onClick={handleClose}
          className="shrink-0 rounded-full p-1.5 text-white/70 hover:text-white"
          aria-label="Închide"
        >
          <IClose size={18} />
        </button>
      </div>

      <div className={fullscreen ? 'flex min-h-0 flex-1' : 'contents'}>
      {fullscreen && signedIn && onOpenChat && onNewChat && (
        <ChatHistorySidebar
          currentId={getActiveCustomerSessionId()}
          refreshKey={messages.length}
          onOpen={(id) => void onOpenChat(id)}
          onDelete={onDeleteChat ?? (async () => {})}
          onNewChat={onNewChat}
          newChatDisabled={ui !== 'idle' || messages.length <= 1}
        />
      )}
      <div className={fullscreen ? 'relative flex min-w-0 flex-1 flex-col' : 'contents'}>
      {historyOpen && !fullscreen && signedIn && onOpenChat && (
        <ChatHistoryPanel
          currentId={getActiveCustomerSessionId()}
          onDelete={onDeleteChat ?? (async () => {})}
          onClose={() => setHistoryOpen(false)}
          onOpen={(id) => {
            setHistoryOpen(false);
            void onOpenChat(id);
          }}
        />
      )}

      {voiceAgentMode ? (
        /* ==================== CHATGPT-STYLE VOICE AGENT STAGE ==================== */
        <div className="voice-stage flex flex-1 flex-col items-center justify-between px-6 py-6">
          <div className="text-center">
            <div className="f-mono text-[11px] uppercase tracking-[0.14em] text-white/55">
              Voice Agent · Română · Local
            </div>
            <div
              className="mt-1.5 text-[14px] font-semibold text-white"
              role="status"
              aria-live="polite"
            >
              {ui === 'connecting'
                ? 'Se pregătește microfonul…'
                : ui === 'listening'
                  ? 'Ascult — vorbește acum'
                  : ui === 'processing'
                    ? 'Procesez local…'
                    : isSpeaking
                      ? 'Larisa vorbește…'
                      : 'Apasă pe cerc ca să vorbești'}
            </div>
          </div>

          {/* Animated Fluid Glowing Orb */}
          <button
            type="button"
            onClick={handleOrbTap}
            disabled={ui === 'processing' || ui === 'connecting'}
            className="voice-orb-wrap focus:outline-none"
            aria-label={
              isSpeaking
                ? 'Întrerupe pe Larisa și vorbește'
                : ui === 'listening'
                  ? 'Trimite mesajul vocal'
                  : 'Începe să vorbești cu Larisa'
            }
          >
            <span
              className="voice-orb-halo"
              style={{
                transform: `scale(${ui === 'listening' ? 1.05 + micLevel * 0.35 : 1})`,
                opacity: ui === 'listening' || isSpeaking ? 1 : 0.65,
              }}
              aria-hidden="true"
            />
            {(ui === 'listening' || isSpeaking) && <span className="voice-orb-ring" aria-hidden="true" />}
            <span
              className={`voice-orb ${orbState}`}
              style={ui === 'listening' ? { transform: `scale(${orbScale.toFixed(3)})`, animation: 'none' } : undefined}
            />
          </button>

          {/* Live Captions Card (shows both live user speech and Larisa's reply text) */}
          <div className="w-full rounded-2xl border border-white/12 bg-white/[0.06] p-4 backdrop-blur-md">
            {ui === 'listening' || ui === 'connecting' ? (
              <div>
                <div className="f-mono text-[10px] uppercase tracking-[0.12em] text-[#FF7A8C]">
                  Tu vorbești {ui === 'listening' ? `· 0:${String(secs).padStart(2, '0')}` : ''}
                </div>
                <p className="mt-1.5 min-h-[44px] text-[13.5px] leading-relaxed text-white/90">
                  {liveInterim
                    ? `„${liveInterim}”`
                    : ui === 'connecting'
                      ? 'Așteaptă o clipă, activez microfonul…'
                      : 'Spune întrebarea ta liber (RO / RU) — trimit automat când faci pauză.'}
                </p>
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="f-mono text-[10px] uppercase tracking-[0.12em] text-cream/80">
                    {isSpeaking ? 'Larisa spune' : 'Ultimul răspuns Larisa'}
                  </span>
                  {latestLarisaMsg?.text && (
                    <button
                      type="button"
                      onClick={() => (isSpeaking ? stopSpeaking() : speakMessage(latestLarisaMsg))}
                      className="text-[11px] font-semibold text-[#FF7A8C] hover:text-white"
                    >
                      {isSpeaking ? 'Oprește' : 'Repetă'}
                    </button>
                  )}
                </div>
                <div className="scroll-thin mt-1.5 max-h-[120px] overflow-y-auto pr-1 text-[13.5px] leading-relaxed text-white/90">
                  {latestLarisaMsg?.text ??
                    'Salut! Sunt Larisa. Apasă pe cerc și întreabă-mă orice despre credite, carduri, MIA sau depozite.'}
                </div>
              </div>
            )}
          </div>

          {/* Bottom ChatGPT-style Circular Controls */}
          <div className="flex items-center justify-center gap-5 pt-1">
            <button
              type="button"
              onClick={() => {
                setVoiceMuted((prev) => {
                  const next = !prev;
                  if (next) stopSpeaking();
                  return next;
                });
              }}
              className={`grid h-12 w-12 place-items-center rounded-full border transition ${
                voiceMuted
                  ? 'border-ruby bg-ruby/25 text-white'
                  : 'border-white/20 bg-white/10 text-white/85 hover:bg-white/20'
              }`}
              aria-label={voiceMuted ? 'Activează sunetul' : 'Dezactivează sunetul'}
              title={voiceMuted ? 'Sunet oprit' : 'Oprește sunetul'}
            >
              <VolumeIcon muted={voiceMuted} size={20} />
            </button>

            <button
              type="button"
              onClick={handleOrbTap}
              disabled={ui === 'processing' || ui === 'connecting'}
              className={`grid h-14 w-14 place-items-center rounded-full text-white shadow-lg transition ${
                ui === 'listening'
                  ? 'bg-[#FF1F3D] hover:bg-[#e11d38]'
                  : 'bg-ruby hover:bg-[#8d0d25]'
              } disabled:opacity-50`}
              aria-label={ui === 'listening' ? 'Oprește și trimite' : 'Vorbește'}
            >
              {ui === 'listening' ? <IStop size={22} /> : <IMic size={24} />}
            </button>

            <button
              type="button"
              onClick={toggleVoiceAgentMode}
              className="grid h-12 w-12 place-items-center rounded-full border border-white/20 bg-white/10 text-white/85 transition hover:bg-white/20"
              aria-label="Ieși din Mod Vocal"
              title="Înapoi la chat text"
            >
              <IClose size={20} />
            </button>
          </div>
        </div>
      ) : (
        <>
          {isSpeaking && (
            <div
              className="flex items-center justify-between gap-2 border-b border-line bg-[#FFF5F6] px-4 py-2 text-[12px]"
              role="status"
              aria-live="polite"
            >
              <div className="flex items-center gap-2 font-semibold text-ruby">
                <span className="flex h-3.5 items-center gap-[2px]" aria-hidden="true">
                  {[0, 1, 2, 3, 4].map((idx) => (
                    <i
                      key={idx}
                      className="block h-full w-[2.5px] rounded-full bg-ruby"
                      style={{
                        animation: `wave 0.75s ease-in-out ${idx * 0.11}s infinite`,
                      }}
                    />
                  ))}
                </span>
                <span>Larisa vorbește…</span>
              </div>
              <button
                type="button"
                onClick={stopSpeaking}
                className="inline-flex items-center gap-1 rounded-full border border-ruby/35 bg-white px-2.5 py-0.5 text-[11px] font-semibold text-ruby transition hover:bg-ruby hover:text-white"
              >
                <VolumeIcon muted size={12} />
                <span>Oprește</span>
              </button>
            </div>
          )}

          <div className="scroll-thin flex-1 space-y-3 overflow-y-auto p-4">
            {messages.map((m) => (
              <Bubble
                key={m.id}
                m={m}
                busy={busy}
                onFollow={onFollow}
                onLogin={onLogin}
                onPanel={onPanel}
                onEditTranscript={onEditTranscript}
                speakingId={speakingId}
                onSpeakMessage={speakMessage}
                onStopSpeaking={stopSpeaking}
                onQuickReply={m === lastChatMessage && ui === 'idle' ? (q) => void onSend({ text: q }) : undefined}
              />
            ))}
            {messages.length <= 1 && (
              <ChipList onPick={(p) => void onSend({ voicePhrase: p })} disabled={ui !== 'idle'} />
            )}
            {busy && last?.role === 'user' && last.voice === false && (
              <div className="flex items-start gap-2">
                <LarisaAvatar size={28} />
                <div className="msg l">
                  <span className="dots">
                    <span />
                    <span />
                    <span />
                  </span>
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {messages.length > 1 && !last?.quickReplies?.length && (
            <ChipList row onPick={(p) => void onSend({ voicePhrase: p })} disabled={ui !== 'idle'} />
          )}

          {ui === 'listening' && liveInterim && (
            <div className="border-t border-line bg-warm px-3.5 py-1.5 text-[12px] text-ink">
              <span className="font-semibold text-ruby">Aud: </span>„{liveInterim}”
            </div>
          )}

          <div className="w-composer flex items-center gap-2.5 border-t border-line p-3">
            <button
              type="button"
              className={`micbtn ${ui === 'listening' ? 'rec' : ''}`}
              onClick={() => void toggleMic()}
              disabled={ui === 'processing' || ui === 'connecting'}
              aria-label={ui === 'listening' ? 'Oprește înregistrarea' : 'Vorbește cu Larisa'}
            >
              {ui === 'listening' ? <IStop size={20} /> : <IMic size={23} />}
            </button>
            {ui === 'idle' ? (
              <div className="inputrow">
                <input
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') sendText();
                  }}
                  placeholder={humanMode ? 'Scrie operatorului…' : 'Vorbește sau scrie un mesaj…'}
                  aria-label="Mesaj pentru Larisa"
                />
                <button
                  type="button"
                  className="sendbtn"
                  onClick={sendText}
                  disabled={!draft.trim()}
                  aria-label="Trimite"
                >
                  <ISend size={18} />
                </button>
              </div>
            ) : (
              <div className="flex min-w-0 flex-1 items-center gap-3">
                {ui === 'listening' ? (
                  <div className="wave rec" aria-hidden="true">
                    {bars.map((_, i) => (
                      <i
                        key={i}
                        style={{
                          animationDelay: `${(i * 0.07) % 0.9}s`,
                          animationDuration: `${0.7 + ((i * 37) % 6) / 10}s`,
                        }}
                      />
                    ))}
                  </div>
                ) : (
                  <div className="wave">
                    <span className="dots">
                      <span />
                      <span />
                      <span />
                    </span>
                  </div>
                )}
                <div
                  className="whitespace-nowrap text-right text-[12.5px] font-bold"
                  style={{ color: ui === 'listening' ? '#FF1F3D' : '#0B0B0D' }}
                  aria-live="polite"
                >
                  {ui === 'connecting'
                    ? 'Pregătesc…'
                    : ui === 'listening'
                      ? 'Ascult…'
                      : 'Procesez local…'}
                  {ui === 'listening' && (
                    <div className="f-mono text-[11px] font-medium text-muted">
                      0:{String(secs).padStart(2, '0')}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </>
      )}
      </div>
      </div>
    </div>
  );
}
