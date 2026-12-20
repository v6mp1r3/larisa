import { useEffect, useRef, useState } from 'react';
import {
  DEMO_PHRASES,
  LARISA_CONFIG,
  makeDemoBlob,
  type LarisaAction,
  type LarisaActionPayload,
  type BankingTab,
  type LarisaAudioBlob,
} from '../services/larisaBackend';
import { IClose, IMic, ISend, IStop, LarisaAvatar } from './Icons';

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
  routeAction?: 'auto' | 'human' | null;
  sttMs?: number | null;
  routeMs?: number | null;
}

export interface ChatMessage {
  id: number;
  role: 'user' | 'larisa' | 'operator' | 'system';
  voice?: boolean;
  text: string | null;
  action?: LarisaAction | null;
  loginPrompt?: boolean;
  panelTab?: BankingTab;
  meta?: MessageMeta;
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
      <div className="mt-2 text-[11px] text-muted">Valori demo, bancă fictivă.</div>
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
  onNewChat?: () => void;
}

function Bubble({ m, busy, onFollow, onLogin, onPanel, onEditTranscript }: BubbleProps) {
  const [showInspector, setShowInspector] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editDraft, setEditDraft] = useState(m.text ?? '');

  useEffect(() => {
    setEditDraft(m.text ?? '');
  }, [m.text]);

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
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-2">
      <LarisaAvatar size={28} />
      <div className="min-w-0 max-w-[86%]">
        <div className="msg l">{m.text}</div>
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
  onSend: (input: SendMessageInput) => Promise<void>;
  onFollow: (text: string) => void;
  onLogin?: () => void;
  onPanel?: (tab: BankingTab) => void;
  onEditTranscript?: (chatId: number, backendId: string, editedText: string) => Promise<void>;
  onNewChat?: () => void;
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
}: LarisaWidgetProps) {
  const [mic, setMic] = useState<'idle' | 'listening' | 'processing'>('idle');
  const [draft, setDraft] = useState('');
  const [secs, setSecs] = useState(0);

  const micCount = useRef(0);
  const endRef = useRef<HTMLDivElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const cancelledRef = useRef(false);

  const ui = mic === 'listening' ? 'listening' : busy || mic === 'processing' ? 'processing' : 'idle';

  const stopStreamTracks = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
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
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
      mediaRecorderRef.current = null;
      stopStreamTracks();
    };
  }, []);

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
      const preferredTypes = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus'];
      const mimeType = preferredTypes.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (evt) => {
        if (evt.data.size > 0) {
          chunksRef.current.push(evt.data);
        }
      };
      recorder.start();
      return true;
    } catch {
      mediaRecorderRef.current = null;
      stopStreamTracks();
      return LARISA_CONFIG.useMock;
    }
  };

  const stopCaptureAndBuildBlob = (fallbackPhrase: string): Promise<LarisaAudioBlob | null> => {
    const recorder = mediaRecorderRef.current;
    mediaRecorderRef.current = null;

    if (!recorder || recorder.state === 'inactive') {
      stopStreamTracks();
      return Promise.resolve(LARISA_CONFIG.useMock ? makeDemoBlob(fallbackPhrase) : null);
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
        if (LARISA_CONFIG.useMock) {
          recorded.mockPhrase = fallbackPhrase;
        }
        resolve(recorded);
      };
      recorder.stop();
    });
  };

  const toggleMic = async () => {
    if (ui === 'processing') return;

    if (mic === 'idle') {
      cancelledRef.current = false;
      setMic('listening');
      const ok = await startRealCapture();
      if (!ok) {
        setMic('idle');
        onFollow(
          'Microfonul nu este disponibil sau permisiunea a fost refuzată în browser. Poți scrie mesajul sau alege un exemplu.',
        );
      }
      return;
    }

    const fallbackPhrase = DEMO_PHRASES[micCount.current++ % DEMO_PHRASES.length];
    setMic('processing');
    const audioBlob = await stopCaptureAndBuildBlob(fallbackPhrase);
    if (audioBlob) {
      await onSend({ audioBlob });
    } else {
      onFollow('Înregistrarea a fost prea scurtă. Încearcă din nou sau scrie mesajul.');
    }
    setMic('idle');
  };

  const handleClose = () => {
    if (mic === 'listening') {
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

  return (
    <div
      className="widget fixed bottom-3 right-3 z-[58] h-[min(660px,calc(100vh-6rem))] w-[calc(100vw-1.5rem)] sm:bottom-5 sm:right-5 sm:w-[410px]"
      role="dialog"
      aria-label="Larisa, asistent bancar"
    >
      <div className="w-head">
        <LarisaAvatar size={42} />
        <div className="min-w-0 flex-1">
          <div className="f-head text-[19px] font-bold leading-tight">Larisa</div>
          <div className="mt-0.5 flex items-center gap-2 text-[12px] text-white/75">
            <i className="sdot" />
            {humanMode ? 'Operator uman conectat · Live' : 'AI Local · Suveran'}
          </div>
        </div>
        {onNewChat && messages.length > 1 && (
          <button
            type="button"
            disabled={ui !== 'idle'}
            onClick={onNewChat}
            className="rounded-lg border border-white/25 px-2.5 py-1 text-[11.5px] font-semibold text-white/90 transition hover:bg-white/15 disabled:opacity-40"
            title="Începe o conversație nouă"
          >
            Chat nou
          </button>
        )}
        <button
          type="button"
          onClick={handleClose}
          className="rounded-full p-2 text-white/70 hover:text-white"
          aria-label="Închide"
        >
          <IClose size={18} />
        </button>
      </div>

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

      {messages.length > 1 && (
        <ChipList row onPick={(p) => void onSend({ voicePhrase: p })} disabled={ui !== 'idle'} />
      )}

      <div className="flex items-center gap-2.5 border-t border-line p-3">
        <button
          type="button"
          className={`micbtn ${ui === 'listening' ? 'rec' : ''}`}
          onClick={() => void toggleMic()}
          disabled={ui === 'processing'}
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
              {ui === 'listening' ? 'Ascult…' : 'Procesez local…'}
              {ui === 'listening' && (
                <div className="f-mono text-[11px] font-medium text-muted">
                  0:{String(secs).padStart(2, '0')}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
