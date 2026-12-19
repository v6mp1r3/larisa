import { useEffect, useRef, useState } from 'react';
import {
  DEMO_PHRASES,
  LARISA_CONFIG,
  makeDemoBlob,
  type LarisaAction,
  type LarisaActionPayload,
  type LarisaAudioBlob,
} from '../services/larisaBackend';
import { IClose, IMic, ISend, IStop, LarisaAvatar } from './Icons';

export interface ChatMessage {
  id: number;
  role: 'user' | 'larisa';
  voice?: boolean;
  text: string | null;
  action?: LarisaAction | null;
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
  onFollow: (text: string) => void;
}

function Bubble({ m, onFollow }: BubbleProps) {
  if (m.role === 'user') {
    return (
      <div className="flex justify-end">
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
      </div>
    );
  }

  return (
    <div className="flex items-start gap-2">
      <LarisaAvatar size={28} />
      <div className="min-w-0 max-w-[86%]">
        <div className="msg l">{m.text}</div>
        {m.action?.payload && <InfoCard payload={m.action.payload} onFollow={onFollow} />}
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
  onSend: (input: SendMessageInput) => Promise<void>;
  onFollow: (text: string) => void;
}

export function LarisaWidget({
  open,
  setOpen,
  messages,
  busy,
  onSend,
  onFollow,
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

  const startRealCapture = async () => {
    chunksRef.current = [];
    if (
      typeof navigator === 'undefined' ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === 'undefined'
    ) {
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (cancelledRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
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
    } catch {
      // Permission denied or microphone unavailable: keep listening UI active with simulated demo fallback.
      mediaRecorderRef.current = null;
      stopStreamTracks();
    }
  };

  const stopCaptureAndBuildBlob = (fallbackPhrase: string): Promise<LarisaAudioBlob> => {
    const recorder = mediaRecorderRef.current;
    mediaRecorderRef.current = null;

    if (!recorder || recorder.state === 'inactive') {
      stopStreamTracks();
      return Promise.resolve(makeDemoBlob(fallbackPhrase));
    }

    return new Promise<LarisaAudioBlob>((resolve) => {
      recorder.onstop = () => {
        const mime = recorder.mimeType || 'audio/webm';
        const recorded = new Blob(chunksRef.current, { type: mime }) as LarisaAudioBlob;
        chunksRef.current = [];
        stopStreamTracks();

        if (recorded.size === 0) {
          resolve(makeDemoBlob(fallbackPhrase));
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
      await startRealCapture();
      return;
    }

    const fallbackPhrase = DEMO_PHRASES[micCount.current++ % DEMO_PHRASES.length];
    setMic('processing');
    const audioBlob = await stopCaptureAndBuildBlob(fallbackPhrase);
    await onSend({ audioBlob });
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
      className="widget fixed bottom-3 right-3 z-[58] h-[min(660px,calc(100vh-6rem))] w-[calc(100vw-1.5rem)] sm:bottom-5 sm:right-5 sm:w-[400px]"
      role="dialog"
      aria-label="Larisa, asistent bancar"
    >
      <div className="w-head">
        <LarisaAvatar size={42} />
        <div className="min-w-0 flex-1">
          <div className="f-head text-[19px] font-bold leading-tight">Larisa</div>
          <div className="mt-0.5 flex items-center gap-2 text-[12px] text-white/75">
            <i className="sdot" /> AI Local · Suveran
          </div>
        </div>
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
          <Bubble key={m.id} m={m} onFollow={onFollow} />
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
              placeholder="Vorbește sau scrie un mesaj…"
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
