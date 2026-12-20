import { useEffect, useRef, useState } from 'react';
import { AccountPanel, type PanelTab } from './components/AccountPanel';
import { ProfileModal } from './components/ProfileModal';
import { ServiceModal, type Service } from './components/ServiceModal';
import { AuthModal } from './components/AuthModal';
import { Header } from './components/Header';
import { Hero } from './components/Hero';
import { ILock } from './components/Icons';
import {
  LarisaWidget,
  type ChatMessage,
  type SendMessageInput,
} from './components/LarisaWidget';
import { Products } from './components/Products';
import { RateStrip } from './components/RateStrip';
import { TryBand } from './components/TryBand';
import { PRODUCTS } from './data/products';
import { OperatorPortal } from './operator/OperatorPortal';
import {
  connectCustomerSocket,
  deleteCustomerChat,
  editMessageTranscript,
  getCustomer,
  LARISA_CONFIG,
  LarisaApiError,
  logoutCustomer,
  makeDemoBlob,
  onCustomerSessionReady,
  openCustomerChat,
  resetCustomerSession,
  sendToLarisaBackend,
  type BankingTab,
  type CustomerAccount,
} from './services/larisaBackend';

const WELCOME: ChatMessage = {
  id: 0,
  role: 'larisa',
  text: 'Salut! Sunt Larisa. Poți vorbi sau scrie liber, așa cum vorbești zilnic.',
  action: null,
};

function isOperatorPath(pathname: string): boolean {
  return pathname === '/operator' || pathname.startsWith('/operator/');
}

function PublicBankSite() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME]);
  const [busy, setBusy] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [humanMode, setHumanMode] = useState(false);
  const [clientName, setClientName] = useState<string | null>(null);
  const [customer, setCustomer] = useState<CustomerAccount | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [panelTab, setPanelTab] = useState<PanelTab | null>(null);
  const [service, setService] = useState<Service | null>(null);
  const [profileOpen, setProfileOpen] = useState(false);
  const pendingTab = useRef<BankingTab | null>(null);

  const idRef = useRef(1);
  const busyRef = useRef(false);
  const seenOperatorMsgIds = useRef(new Set<string>());
  const nid = () => idRef.current++;

  useEffect(() => {
    void getCustomer().then(setCustomer);
  }, []);

  useEffect(() => {
    // Always start a fresh backend session when a fresh public chat view mounts.
    resetCustomerSession();
    return onCustomerSessionReady((session) => {
      setSessionId(session.id);
      setClientName(session.customer_alias);
      setHumanMode(session.control_mode === 'human');
    });
  }, []);

  useEffect(() => {
    if (!sessionId) return undefined;
    return connectCustomerSocket(sessionId, (payload) => {
      if (payload.session) {
        setHumanMode(payload.session.control_mode === 'human');
      }
      if (payload.event === 'operator_joined') {
        setMessages((m) => [
          ...m,
          {
            id: nid(),
            role: 'system',
            text: 'Un operator uman a preluat conversația.',
          },
        ]);
      } else if (payload.event === 'session_resolved' || payload.session?.status === 'resolved') {
        resetCustomerSession();
        setSessionId(null);
        setHumanMode(false);
        setMessages((m) => [
          ...m,
          {
            id: nid(),
            role: 'system',
            text: 'Conversația a fost marcată rezolvată. Următorul mesaj va deschide o sesiune nouă.',
          },
        ]);
      } else if (payload.event === 'operator_left') {
        setMessages((m) => [
          ...m,
          {
            id: nid(),
            role: 'system',
            text: 'Conversația a revenit la asistentul AI Larisa.',
          },
        ]);
      } else if (payload.event === 'operator_message' && payload.message) {
        if (seenOperatorMsgIds.current.has(payload.message.id)) return;
        seenOperatorMsgIds.current.add(payload.message.id);
        const text = payload.message.raw_text;
        const quickReplies = payload.quick_replies?.length ? payload.quick_replies : undefined;
        setMessages((m) => [...m, { id: nid(), role: 'operator', text, quickReplies }]);
      }
    });
  }, [sessionId]);

  const go = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (PRODUCTS.some((p) => p.id === id)) {
      setFlash(id);
      window.setTimeout(() => setFlash(null), 1400);
    }
  };

  const pushLarisa = (text: string) => {
    setMessages((m) => [...m, { id: nid(), role: 'larisa', text, action: null }]);
  };

  // The customer said that it is solved: the next message starts a new conversation.
  const endConversation = () => {
    resetCustomerSession();
    setSessionId(null);
    setHumanMode(false);
    setMessages((m) => [
      ...m,
      { id: nid(), role: 'system', text: 'Conversație rezolvată. Următorul mesaj deschide una nouă.' },
    ]);
  };

  const handleSend = async ({ text, voicePhrase, audioBlob }: SendMessageInput) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setOpen(true);

    const isVoiceUi = audioBlob != null || voicePhrase != null;
    const initialUserText = audioBlob != null ? null : (voicePhrase ?? text ?? '');
    const uid = nid();
    setMessages((m) => [
      ...m,
      { id: uid, role: 'user', voice: isVoiceUi, text: initialUserText },
    ]);

    try {
      const resolvedBlob =
        audioBlob ??
        (voicePhrase != null && LARISA_CONFIG.useMock ? makeDemoBlob(voicePhrase) : null);
      const res = await sendToLarisaBackend({
        audioBlob: resolvedBlob,
        text: audioBlob != null ? '' : (voicePhrase ?? text ?? ''),
      });
      setMessages((m) => {
        const updated = m.map((x) =>
          x.id === uid
            ? {
                ...x,
                text: res.rawTranscript,
                meta: {
                  backendId: res.messageId,
                  normalizedText: res.normalizedText,
                  department: res.routeAction ? res.intent : undefined, // not scored while a human answers
                  confidence: res.confidence,
                  allScores: res.allScores,
                  routeAction: res.routeAction,
                  sttMs: res.sttMs,
                  routeMs: res.routeMs,
                },
              }
            : x,
        );
        if (res.reply != null) {
          const withReply = updated.concat({
            id: nid(),
            role: 'larisa',
            text: res.reply,
            spokenTextEn: res.spokenTextEn ?? null,
            audioUrl: res.audioUrl ?? null,
            action: res.action,
            loginPrompt: res.loginRequired,
            panelTab: res.bankingHint ?? undefined,
            quickReplies: res.quickReplies,
          });
          // The confirmation code arrives as a text message on the phone, not as something Larisa says.
          return res.sms
            ? withReply.concat({ id: nid(), role: 'system', text: res.sms, sms: true })
            : withReply;
        }
        return updated;
      });
      if (res.session?.status === 'resolved') endConversation();
    } catch (err) {
      const errMsg =
        err instanceof LarisaApiError && err.status === 422
          ? 'Nu am detectat voce clară în înregistrare. Încearcă din nou sau scrie mesajul.'
          : err instanceof LarisaApiError && err.status === 400
            ? `Nu am putut procesa înregistrarea audio (${err.message}). Încearcă din nou sau scrie mesajul.`
            : 'Ceva nu a mers la conectarea cu serverul local. Verifică dacă backend-ul rulează pe portul 8000.';
      setMessages((m) =>
        m
          .map((x) => (x.id === uid ? { ...x, text: x.text ?? '…' } : x))
          .concat({
            id: nid(),
            role: 'larisa',
            text: errMsg,
            action: null,
          }),
      );
    }

    busyRef.current = false;
    setBusy(false);
  };

  const handleEditTranscript = async (chatId: number, backendId: string, editedText: string) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    try {
      const res = await editMessageTranscript(backendId, editedText);
      setMessages((m) => {
        const updated = m.map((x) =>
          x.id === chatId
            ? {
                ...x,
                text: res.rawTranscript,
                meta: {
                  backendId: res.messageId,
                  normalizedText: res.normalizedText,
                  department: res.routeAction ? res.intent : undefined, // not scored while a human answers
                  confidence: res.confidence,
                  allScores: res.allScores,
                  routeAction: res.routeAction,
                  sttMs: res.sttMs,
                  routeMs: res.routeMs,
                },
              }
            : x,
        );
        if (res.reply != null) {
          return updated.concat({
            id: nid(),
            role: 'larisa',
            text: res.reply,
            spokenTextEn: res.spokenTextEn ?? null,
            audioUrl: res.audioUrl ?? null,
            action: res.action,
            quickReplies: res.quickReplies,
          });
        }
        return updated;
      });
      if (res.session?.status === 'resolved') endConversation();
    } catch {
      pushLarisa('Nu am putut actualiza transcrierea. Încearcă din nou.');
    }
    busyRef.current = false;
    setBusy(false);
  };

  const handleAuthenticated = (account: CustomerAccount) => {
    setCustomer(account);
    setAuthOpen(false);
    if (pendingTab.current) {
      openTarget(pendingTab.current);
      pendingTab.current = null;
      return;
    }
    setMessages((m) => [
      ...m,
      { id: nid(), role: 'larisa', text: `Bine ai venit, ${account.name}! Trimite din nou cererea.`, action: null },
    ]);
  };

  const openTarget = (tab: BankingTab) => {
    if (tab === 'credit_close') setPanelTab('credits');
    else setService(tab);
  };

  const openService = (tab: BankingTab) => {
    if (customer) {
      openTarget(tab);
    } else {
      pendingTab.current = tab;
      setAuthOpen(true);
    }
  };

  const handleLogout = () => {
    void logoutCustomer().then(() => {
      setCustomer(null);
      // The next visitor must not see this customer's chat.
      resetCustomerSession();
      seenOperatorMsgIds.current.clear();
      setSessionId(null);
      setHumanMode(false);
      setMessages([WELCOME]);
    });
  };

  const handleDeleteChat = async (id: string) => {
    await deleteCustomerChat(id); // throws on failure, so the list keeps the chat
    // Deleting the chat that is open leaves an empty window, so start a fresh one.
    if (id === sessionId) {
      resetCustomerSession();
      seenOperatorMsgIds.current.clear();
      setSessionId(null);
      setHumanMode(false);
      setMessages([WELCOME]);
    }
  };

  const handleOpenChat = async (id: string) => {
    if (busyRef.current) return;
    try {
      const detail = await openCustomerChat(id);
      seenOperatorMsgIds.current.clear();
      const restored: ChatMessage[] = detail.messages.map((m) => ({
        id: nid(),
        role: m.sender === 'customer' ? 'user' : m.sender === 'operator' ? 'operator' : 'larisa',
        voice: m.sender === 'customer' && m.input_type === 'voice',
        text: m.sender === 'customer' ? (m.edited_text ?? m.raw_text) : m.raw_text,
        action: null,
      }));
      // Operator messages already shown must not be added again when the live socket reconnects.
      detail.messages.forEach((m) => {
        if (m.sender === 'operator') seenOperatorMsgIds.current.add(m.id);
      });
      setSessionId(detail.id);
      setHumanMode(detail.control_mode === 'human');
      setMessages(restored.length > 0 ? restored : [WELCOME]);
    } catch {
      pushLarisa('Nu am putut deschide conversația. Încearcă din nou.');
    }
  };

  const handleNewChat = () => {
    if (busyRef.current) return;
    resetCustomerSession();
    seenOperatorMsgIds.current.clear();
    setSessionId(null);
    setHumanMode(false);
    setClientName(null);
    setMessages([WELCOME]);
  };

  const ask = (q: string) => void handleSend({ text: q });
  const tryPhrase = (p: string) => void handleSend({ voicePhrase: p });

  return (
    <div>
      <Header
        go={go}
        openLarisa={() => setOpen(true)}
        customer={customer}
        onAuth={() => setAuthOpen(true)}
        onProfile={() => setProfileOpen(true)}
        onAccount={() => setPanelTab('account')}
        onLogout={handleLogout}
      />
      <main>
        <Hero openLarisa={() => setOpen(true)} go={go} tryPhrase={tryPhrase} />
        <RateStrip onExchange={() => openService('exchange')} />
        <Products flash={flash} ask={ask} openService={openService} />
        <TryBand tryPhrase={tryPhrase} />
      </main>
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-6 text-xs text-muted">
          <span>© Nistru Banca · Bancă fictivă, creată pentru hackathon. Nicio dată reală.</span>
          <span className="flex items-center gap-2">
            <ILock size={13} /> Larisa rulează 100% local · 0 API-uri externe
          </span>
        </div>
      </footer>
      <LarisaWidget
        open={open}
        setOpen={setOpen}
        messages={messages}
        busy={busy}
        humanMode={humanMode}
        clientName={clientName}
        onSend={handleSend}
        onFollow={pushLarisa}
        onLogin={() => setAuthOpen(true)}
        onPanel={openService}
        onEditTranscript={handleEditTranscript}
        onNewChat={handleNewChat}
        signedIn={customer !== null}
        onOpenChat={handleOpenChat}
        onDeleteChat={handleDeleteChat}
      />
      {customer && profileOpen && (
        <ProfileModal
          onClose={() => setProfileOpen(false)}
          onUpdated={(a) => setCustomer((c) => (c ? { ...c, name: a.name, email: a.email } : c))}
          onDone={() => undefined}
        />
      )}
      {customer && service && (
        <ServiceModal
          service={service}
          onClose={() => setService(null)}
          onOpenAccount={() => setPanelTab('credits')}
          onDone={(text) => {
            setMessages((m) => [...m, { id: nid(), role: 'larisa', text, action: null }]);
          }}
        />
      )}
      {customer && panelTab && (
        <AccountPanel
          initialTab={panelTab}
          onClose={() => setPanelTab(null)}
          onDone={(text) => {
            setMessages((m) => [...m, { id: nid(), role: 'larisa', text, action: null }]);
          }}
        />
      )}
      {authOpen && (
        <AuthModal
          onClose={() => {
            pendingTab.current = null;
            setAuthOpen(false);
          }}
          onDone={handleAuthenticated}
        />
      )}
    </div>
  );
}

export function App() {
  const [pathname, setPathname] = useState(() => window.location.pathname);

  useEffect(() => {
    const onPopState = () => setPathname(window.location.pathname);
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  if (isOperatorPath(pathname)) {
    return <OperatorPortal />;
  }

  return <PublicBankSite />;
}

export default App;
