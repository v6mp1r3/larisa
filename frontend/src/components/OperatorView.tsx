import { useCallback, useEffect, useRef, useState } from 'react';
import {
  connectOperatorSocket,
  LarisaApiError,
  operatorGetSession,
  operatorListSessions,
  operatorLogin,
  operatorLogout,
  operatorRelease,
  operatorReply,
  operatorTakeover,
  type BackendMessage,
  type BackendSession,
} from '../services/larisaBackend';
import { ILock, ISend, Mark } from './Icons';

function sortSessions(list: BackendSession[]): BackendSession[] {
  return [...list].sort((a, b) => {
    if (a.fraud_flag !== b.fraud_flag) return a.fraud_flag ? -1 : 1;
    const rank = (s: BackendSession['status']) => (s === 'escalated' ? 0 : s === 'active' ? 1 : 2);
    if (rank(a.status) !== rank(b.status)) return rank(a.status) - rank(b.status);
    return b.updated_at.localeCompare(a.updated_at);
  });
}

interface OperatorViewProps {
  onBackToCustomer: () => void;
}

export function OperatorView({ onBackToCustomer }: OperatorViewProps) {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [pin, setPin] = useState('2026');
  const [authError, setAuthError] = useState<string | null>(null);
  const [sessions, setSessions] = useState<BackendSession[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<BackendMessage[]>([]);
  const [replyText, setReplyText] = useState('');
  const [busyAction, setBusyAction] = useState(false);

  const selectedIdRef = useRef<string | null>(null);
  selectedIdRef.current = selectedId;

  const refreshSessions = useCallback(async () => {
    try {
      const list = sortSessions(await operatorListSessions());
      setSessions(list);
      setAuthed(true);
      if (list.length > 0 && !selectedIdRef.current) {
        setSelectedId(list[0].id);
      }
    } catch (err) {
      if (err instanceof LarisaApiError && err.status === 401) {
        setAuthed(false);
      }
    }
  }, []);

  useEffect(() => {
    void refreshSessions();
  }, [refreshSessions]);

  useEffect(() => {
    if (!authed || !selectedId) return;
    let active = true;
    operatorGetSession(selectedId)
      .then((detail) => {
        if (active) {
          setMessages(detail.messages);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [authed, selectedId]);

  useEffect(() => {
    if (!authed) return undefined;
    return connectOperatorSocket((payload) => {
      if (payload.session) {
        const updated = payload.session;
        setSessions((prev) => {
          const exists = prev.some((s) => s.id === updated.id);
          const next = exists
            ? prev.map((s) => (s.id === updated.id ? updated : s))
            : [updated, ...prev];
          return sortSessions(next);
        });
        if (!selectedIdRef.current) {
          setSelectedId(updated.id);
        }
      }
      if (payload.session && payload.session.id === selectedIdRef.current) {
        if (payload.message) {
          const msg = payload.message;
          setMessages((prev) => {
            const idx = prev.findIndex((m) => m.id === msg.id);
            if (idx >= 0) {
              const copy = [...prev];
              copy[idx] = msg;
              return copy;
            }
            return [...prev, msg];
          });
        }
        if (payload.ai_message) {
          const ai = payload.ai_message;
          setMessages((prev) => (prev.some((m) => m.id === ai.id) ? prev : [...prev, ai]));
        }
      }
    });
  }, [authed]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      await operatorLogin(pin.trim());
      await refreshSessions();
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Autentificare eșuată');
    }
  };

  const handleLogout = async () => {
    await operatorLogout();
    setAuthed(false);
    setSessions([]);
    setSelectedId(null);
    setMessages([]);
  };

  const selectedSession = sessions.find((s) => s.id === selectedId) ?? null;

  const handleTakeoverToggle = async () => {
    if (!selectedSession || busyAction) return;
    setBusyAction(true);
    try {
      const updated =
        selectedSession.control_mode === 'human'
          ? await operatorRelease(selectedSession.id)
          : await operatorTakeover(selectedSession.id);
      setSessions((prev) => sortSessions(prev.map((s) => (s.id === updated.id ? updated : s))));
    } finally {
      setBusyAction(false);
    }
  };

  const handleSendReply = async (e: React.FormEvent) => {
    e.preventDefault();
    const text = replyText.trim();
    if (!selectedSession || !text || busyAction) return;
    setBusyAction(true);
    try {
      const msg = await operatorReply(selectedSession.id, text);
      setReplyText('');
      setMessages((prev) => (prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]));
      await refreshSessions();
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div className="min-h-screen bg-warm text-ink">
      <header className="border-b border-line bg-ink text-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4">
          <div className="flex items-center gap-3">
            <Mark size={30} fg="#A6102B" dark="#fff" />
            <div>
              <div className="f-head text-lg font-bold leading-none">
                Nistru Banca · Consolă Supervizor
              </div>
              <div className="mt-0.5 flex items-center gap-1.5 text-[11.5px] text-white/70">
                <ILock size={12} /> Rutare suverană locală · Supraveghere live
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onBackToCustomer}
              className="rounded-full border border-white/25 px-4 py-1.5 text-xs font-semibold text-white hover:border-white"
            >
              ← Vedere client
            </button>
            {authed && (
              <button
                type="button"
                onClick={() => void handleLogout()}
                className="rounded-full bg-white/10 px-3.5 py-1.5 text-xs font-semibold text-white/85 hover:bg-white/20"
              >
                Ieșire
              </button>
            )}
          </div>
        </div>
      </header>

      {authed === false ? (
        <main className="mx-auto max-w-md px-4 pt-16">
          <form
            onSubmit={(e) => void handleLogin(e)}
            className="rounded-2xl border border-line bg-white p-7 shadow-sm"
          >
            <div className="tag mb-1.5">Acces local</div>
            <h1 className="f-head text-2xl font-bold">Autentificare operator</h1>
            <p className="mt-1.5 text-sm text-muted">
              Introdu PIN-ul local pentru a monitoriza sesiunile și alertele antifraudă (implicit:{' '}
              <code className="f-mono font-bold text-ink">2026</code>).
            </p>
            <input
              type="password"
              value={pin}
              onChange={(e) => setPin(e.target.value)}
              placeholder="PIN operator"
              className="f-mono mt-5 w-full rounded-xl border border-line bg-warm px-4 py-2.5 text-base outline-none focus:border-ruby focus:bg-white"
              aria-label="PIN operator"
            />
            {authError && <p className="mt-2 text-xs font-semibold text-ruby">{authError}</p>}
            <button type="submit" className="btn btn-ruby mt-5 w-full">
              Deschide consola
            </button>
          </form>
        </main>
      ) : authed === null ? (
        <div className="p-10 text-center text-sm text-muted">Se încarcă sesiunile…</div>
      ) : (
        <main className="mx-auto grid max-w-7xl gap-5 px-4 py-6 lg:grid-cols-12">
          <section className="space-y-3 lg:col-span-5">
            <div className="flex items-center justify-between">
              <h2 className="f-head text-lg font-bold">Sesiuni active ({sessions.length})</h2>
              <button
                type="button"
                onClick={() => void refreshSessions()}
                className="text-xs font-semibold text-ruby hover:underline"
              >
                Reîmprospătează
              </button>
            </div>

            {sessions.map((s) => {
              const active = s.id === selectedId;
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setSelectedId(s.id)}
                  className={`w-full rounded-2xl border p-4 text-left transition ${
                    active
                      ? 'border-ruby bg-white shadow-md ring-2 ring-ruby/15'
                      : 'border-line bg-white hover:border-ruby/50'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="f-head text-base font-bold">{s.customer_alias}</span>
                    <div className="flex items-center gap-1.5 text-[11px] font-bold">
                      {s.fraud_flag && (
                        <span className="rounded-full bg-ruby px-2.5 py-0.5 text-white">
                          FRAUDĂ
                        </span>
                      )}
                      {!s.fraud_flag && s.status === 'escalated' && (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-amber-900">
                          ESCALADAT
                        </span>
                      )}
                      <span className="f-mono rounded-full bg-warm px-2.5 py-0.5 text-ink">
                        {s.department ?? 'NEALOCAT'}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 ${
                          s.control_mode === 'human'
                            ? 'bg-ink text-white'
                            : 'border border-line text-muted'
                        }`}
                      >
                        {s.control_mode === 'human' ? 'UMAN' : 'AI'}
                      </span>
                    </div>
                  </div>
                  <pre className="f-mono mt-2.5 whitespace-pre-wrap rounded-xl bg-warm p-2.5 text-[11.5px] leading-relaxed text-ink/90">
                    {s.live_resume}
                  </pre>
                </button>
              );
            })}
          </section>

          <section className="flex h-[calc(100vh-8.5rem)] min-h-[500px] flex-col rounded-2xl border border-line bg-white lg:col-span-7">
            {!selectedSession ? (
              <div className="m-auto text-sm text-muted">Selectează o sesiune din stânga.</div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
                  <div>
                    <div className="f-head text-lg font-bold">{selectedSession.customer_alias}</div>
                    <div className="text-xs text-muted">
                      Departament:{' '}
                      <b className="f-mono text-ink">{selectedSession.department ?? '—'}</b> · Mod:{' '}
                      <b className="text-ink">
                        {selectedSession.control_mode === 'human' ? 'Operator uman' : 'Rutare AI'}
                      </b>
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={() => void handleTakeoverToggle()}
                    className={`rounded-full px-4 py-2 text-xs font-bold transition disabled:opacity-40 ${
                      selectedSession.control_mode === 'human'
                        ? 'border border-line bg-warm text-ink hover:border-ink'
                        : 'bg-ruby text-white hover:bg-ruby-deep'
                    }`}
                  >
                    {selectedSession.control_mode === 'human'
                      ? 'Redă controlul la AI'
                      : 'Preia discuția (Takeover)'}
                  </button>
                </div>

                <div className="scroll-thin flex-1 space-y-3 overflow-y-auto p-5">
                  {messages.map((m) => {
                    const isCust = m.sender === 'customer';
                    const isOp = m.sender === 'operator';
                    return (
                      <div
                        key={m.id}
                        className={`flex flex-col ${isCust ? 'items-start' : 'items-end'}`}
                      >
                        <div className="mb-1 flex items-center gap-2 text-[11px] text-muted">
                          <span className="font-bold uppercase">
                            {isCust
                              ? `Client (${m.input_type})`
                              : isOp
                                ? 'Operator uman'
                                : `Agent AI (${m.department ?? 'AUTO'})`}
                          </span>
                          {m.department && isCust && (
                            <span className="f-mono rounded bg-warm px-1.5 py-0.5 text-ink">
                              {m.department}{' '}
                              {m.probability != null ? `${Math.round(m.probability * 100)}%` : ''}
                            </span>
                          )}
                          {m.stt_ms != null && (
                            <span className="f-mono">STT {m.stt_ms}ms</span>
                          )}
                          {m.route_ms != null && (
                            <span className="f-mono">Route {m.route_ms}ms</span>
                          )}
                        </div>
                        <div
                          className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${
                            isCust
                              ? 'border border-line bg-warm text-ink'
                              : isOp
                                ? 'bg-ruby text-white'
                                : 'bg-ink text-white'
                          }`}
                        >
                          {m.edited_text ?? m.raw_text}
                          {isCust &&
                            m.normalized_text &&
                            m.normalized_text !== (m.edited_text ?? m.raw_text) && (
                              <div className="f-mono mt-1.5 border-t border-line pt-1 text-[11.5px] text-muted">
                                norm: {m.normalized_text}
                              </div>
                            )}
                        </div>
                      </div>
                    );
                  })}
                </div>

                <form
                  onSubmit={(e) => void handleSendReply(e)}
                  className="flex items-center gap-2.5 border-t border-line p-3.5"
                >
                  <input
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    placeholder="Scrie răspunsul către client (preia automat sesiunea în mod uman)…"
                    className="min-w-0 flex-1 rounded-full border border-line bg-warm px-4 py-2.5 text-sm outline-none focus:border-ruby focus:bg-white"
                  />
                  <button
                    type="submit"
                    disabled={!replyText.trim() || busyAction}
                    className="sendbtn !h-10 !w-10"
                    aria-label="Trimite răspuns operator"
                  >
                    <ISend size={18} />
                  </button>
                </form>
              </>
            )}
          </section>
        </main>
      )}
    </div>
  );
}
