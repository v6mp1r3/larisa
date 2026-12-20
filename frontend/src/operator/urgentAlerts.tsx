import { useEffect, useRef, useState } from 'react';
import type { OperatorTicket } from '../services/operatorBackend';

const SOUND_KEY = 'nistru_operator_alert_sound';

type Permission = NotificationPermission | 'unsupported';

function currentPermission(): Permission {
  return typeof Notification === 'undefined' ? 'unsupported' : Notification.permission;
}

/** Three short beeps, or four higher and faster ones for a possible fraud. Failure to play is harmless. */
function ring(ctxRef: { current: AudioContext | null }, fraud: boolean): void {
  try {
    const Ctor =
      window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctor) return;
    const ctx = ctxRef.current ?? new Ctor();
    ctxRef.current = ctx;
    void ctx.resume();
    const beeps = fraud ? 4 : 3;
    const step = fraud ? 0.18 : 0.3;
    const freq = fraud ? 1040 : 820;
    for (let i = 0; i < beeps; i += 1) {
      const t = ctx.currentTime + i * step;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.value = i % 2 === 0 ? freq : freq * 0.75;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.28, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + step * 0.8);
      osc.connect(gain).connect(ctx.destination);
      osc.start(t);
      osc.stop(t + step);
    }
  } catch {
    /* no sound available */
  }
}

export interface UrgentAlerts {
  soundOn: boolean;
  toggleSound: () => void;
  permission: Permission;
  enableDesktop: () => void;
}

/**
 * Alerts for chats where the customer needs a person now.
 * A new one rings once, flashes the tab title and, when the tab is hidden, shows a desktop notice.
 * Chats already waiting when the page opens do not ring: the banner shows them.
 */
export function useUrgentAlerts(waiting: OperatorTicket[], ready: boolean): UrgentAlerts {
  const [soundOn, setSoundOn] = useState(() => localStorage.getItem(SOUND_KEY) !== 'off');
  const [permission, setPermission] = useState<Permission>(currentPermission);
  const known = useRef<Set<string> | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const soundRef = useRef(soundOn);
  const permRef = useRef(permission);
  soundRef.current = soundOn;
  permRef.current = permission;

  useEffect(() => {
    if (!ready) return;
    const ids = new Set(waiting.map((t) => t.id));
    if (known.current === null) {
      known.current = ids;
      return;
    }
    const fresh = waiting.filter((t) => !known.current?.has(t.id));
    known.current = ids; // a chat that leaves the queue and comes back rings again
    if (fresh.length === 0) return;
    if (soundRef.current) ring(ctxRef, fresh.some((t) => t.fraudFlag));
    if (permRef.current === 'granted' && document.hidden) {
      fresh.forEach((t) => {
        try {
          new Notification(
            t.fraudFlag
              ? 'Posibilă fraudă: client în așteptare'
              : t.requests?.some((r) => r.status === 'pending')
                ? 'O cerere așteaptă confirmarea ta'
                : 'Un client cere un operator',
            {
            body: `${t.clientName}: ${t.summary}`.slice(0, 140),
            tag: t.id,
            },
          );
        } catch {
          /* notices blocked */
        }
      });
    }
  }, [waiting, ready]);

  // Flash the tab title while anyone is waiting.
  const count = waiting.length;
  useEffect(() => {
    if (count === 0) return undefined;
    const base = document.title;
    let on = false;
    const timer = window.setInterval(() => {
      on = !on;
      document.title = on ? `⚠ (${count}) Client cere operator` : base;
    }, 1000);
    return () => {
      window.clearInterval(timer);
      document.title = base;
    };
  }, [count]);

  const toggleSound = () => {
    const next = !soundOn;
    setSoundOn(next);
    localStorage.setItem(SOUND_KEY, next ? 'on' : 'off');
    if (next) ring(ctxRef, false); // also lets the browser allow sound
  };

  const enableDesktop = () => {
    if (typeof Notification === 'undefined') return;
    void Notification.requestPermission().then(setPermission);
  };

  return { soundOn, toggleSound, permission, enableDesktop };
}

interface BannerProps {
  waiting: OperatorTicket[];
  alerts: UrgentAlerts;
  onTake: () => void;
}

/** Red bar at the top of every tab while a customer waits for a person. */
export function UrgentBanner({ waiting, alerts, onTake }: BannerProps) {
  if (waiting.length === 0) return null;
  const fraud = waiting.some((t) => t.fraudFlag);
  const asked = waiting.filter((t) => !t.requests?.some((r) => r.status === 'pending')).length;
  const requests = waiting.length - asked;
  const longest = Math.max(...waiting.map((t) => t.createdAgoMin));
  const names = waiting
    .slice(0, 2)
    .map((t) => t.clientName)
    .join(', ');
  const more = waiting.length > 2 ? ` și încă ${waiting.length - 2}` : '';
  return (
    <div
      role="alert"
      className="urgent-pulse sticky top-0 z-30 mb-5 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-[14px] bg-ruby px-5 py-3.5 text-white shadow-[0_12px_30px_-14px_rgba(166,16,43,0.8)]"
    >
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
        <path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8" />
        <path d="M10.3 20a2 2 0 0 0 3.4 0" />
      </svg>
      <div className="min-w-0 flex-1">
        <div className="text-[15px] font-bold">
          {[
            asked === 1 ? '1 client cere un operator' : asked > 1 ? `${asked} clienți cer un operator` : '',
            requests === 1 ? '1 cerere de confirmat' : requests > 1 ? `${requests} cereri de confirmat` : '',
          ]
            .filter(Boolean)
            .join(' · ')}
          {fraud ? ' · posibilă fraudă' : ''}
        </div>
        <div className="truncate text-[13px] text-white/85">
          {names}
          {more} · așteaptă de {longest} min
        </div>
      </div>
      <button
        type="button"
        onClick={onTake}
        className="rounded-[10px] bg-white px-4 py-2 text-[13.5px] font-bold text-ruby transition hover:bg-[#FDF1F3]"
      >
        Vezi conversația
      </button>
      <div className="flex items-center gap-2 text-[12px]">
        <button
          type="button"
          onClick={alerts.toggleSound}
          aria-pressed={alerts.soundOn}
          className="rounded-full border border-white/45 px-3 py-1 font-semibold text-white/95 hover:bg-white/15"
        >
          Sunet: {alerts.soundOn ? 'pornit' : 'oprit'}
        </button>
        {alerts.permission === 'default' && (
          <button
            type="button"
            onClick={alerts.enableDesktop}
            className="rounded-full border border-white/45 px-3 py-1 font-semibold text-white/95 hover:bg-white/15"
          >
            Notificări desktop
          </button>
        )}
      </div>
    </div>
  );
}
