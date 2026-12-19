import { useEffect, useRef, useState } from 'react';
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
import { makeDemoBlob, sendToLarisaBackend } from './services/larisaBackend';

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

  const idRef = useRef(1);
  const busyRef = useRef(false);
  const nid = () => idRef.current++;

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

  const handleSend = async ({ text, voicePhrase, audioBlob }: SendMessageInput) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setOpen(true);

    const isVoice = audioBlob != null || voicePhrase != null;
    const uid = nid();
    setMessages((m) => [
      ...m,
      { id: uid, role: 'user', voice: isVoice, text: isVoice ? null : (text ?? '') },
    ]);

    try {
      const resolvedBlob = audioBlob ?? (voicePhrase != null ? makeDemoBlob(voicePhrase) : null);
      const res = await sendToLarisaBackend({
        audioBlob: isVoice ? resolvedBlob : null,
        text: isVoice ? '' : (text ?? ''),
      });
      setMessages((m) =>
        m
          .map((x) => (x.id === uid ? { ...x, text: res.rawTranscript } : x))
          .concat({ id: nid(), role: 'larisa', text: res.reply, action: res.action }),
      );
    } catch {
      setMessages((m) =>
        m
          .map((x) => (x.id === uid ? { ...x, text: x.text ?? '…' } : x))
          .concat({
            id: nid(),
            role: 'larisa',
            text: 'Ceva nu a mers. Încearcă din nou, te rog.',
            action: null,
          }),
      );
    }

    busyRef.current = false;
    setBusy(false);
  };

  const ask = (q: string) => void handleSend({ text: q });
  const tryPhrase = (p: string) => void handleSend({ voicePhrase: p });

  return (
    <div>
      <Header go={go} openLarisa={() => setOpen(true)} />
      <main>
        <Hero openLarisa={() => setOpen(true)} go={go} tryPhrase={tryPhrase} />
        <RateStrip />
        <Products flash={flash} ask={ask} />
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
        onSend={handleSend}
        onFollow={pushLarisa}
      />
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
