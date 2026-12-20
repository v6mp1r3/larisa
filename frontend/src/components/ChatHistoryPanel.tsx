import { useEffect, useState } from 'react';
import { listCustomerChats, type ChatListItem } from '../services/larisaBackend';
import { IClose, IPlus } from './Icons';

function formatWhen(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const sameDay = d.toDateString() === new Date().toDateString();
  return sameDay
    ? d.toLocaleTimeString('ro-RO', { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString('ro-RO', { day: '2-digit', month: 'short' });
}

/** The signed-in customer's chats. Loads again whenever refreshKey changes (a new message, a new chat). */
function useCustomerChats(refreshKey: number) {
  const [chats, setChats] = useState<ChatListItem[] | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let alive = true;
    listCustomerChats()
      .then((rows) => {
        if (!alive) return;
        setChats(rows);
        setError('');
      })
      .catch(() => {
        if (alive) setError('Nu am putut încărca istoricul.');
      });
    return () => {
      alive = false;
    };
  }, [refreshKey]);
  return { chats, error };
}

interface ListProps {
  chats: ChatListItem[] | null;
  error: string;
  currentId: string | null;
  onOpen: (id: string) => void;
  large?: boolean;
}

function ChatList({ chats, error, currentId, onOpen, large = false }: ListProps) {
  if (error) return <div className="p-6 text-center text-[13px] text-ruby">{error}</div>;
  if (chats === null) return <div className="p-6 text-center text-[13px] text-muted">Se încarcă…</div>;
  if (chats.length === 0) {
    return (
      <div className="p-6 text-center text-[13px] text-muted">
        Nu ai încă conversații salvate. Scrie-i Larisei și apar aici.
      </div>
    );
  }
  return (
    <ul className={large ? 'space-y-1 p-2.5' : 'divide-y divide-line'}>
      {chats.map((c) => {
        const current = c.id === currentId;
        return (
          <li key={c.id}>
            <button
              type="button"
              onClick={() => onOpen(c.id)}
              aria-current={current}
              className={`block w-full text-left transition hover:bg-warm ${
                large ? 'rounded-xl px-3.5 py-3' : 'px-4 py-3'
              } ${current ? 'bg-[#FDF1F3]' : ''}`}
            >
              <div className="flex items-baseline justify-between gap-3">
                <span className={`font-semibold text-ink ${large ? 'text-[15px]' : 'text-[14px]'}`}>
                  {c.topic || 'Conversație'}
                </span>
                <span className="shrink-0 text-[11.5px] text-muted">{formatWhen(c.updated_at)}</span>
              </div>
              <div className={`mt-0.5 truncate text-muted ${large ? 'text-[13.5px]' : 'text-[12.5px]'}`}>
                {c.preview || '—'}
              </div>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

interface PanelProps {
  currentId: string | null;
  onOpen: (id: string) => void;
  onClose: () => void;
}

/** Small window: the earlier chats sit over the message list. */
export function ChatHistoryPanel({ currentId, onOpen, onClose }: PanelProps) {
  const { chats, error } = useCustomerChats(0);
  return (
    <div className="absolute inset-x-0 bottom-0 top-[70px] z-10 flex flex-col bg-white">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <div className="f-head text-[15px] font-bold text-ink">Conversațiile mele</div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-full p-1.5 text-muted hover:bg-warm hover:text-ink"
          aria-label="Închide istoricul"
        >
          <IClose size={16} />
        </button>
      </div>
      <div className="scroll-thin flex-1 overflow-y-auto">
        <ChatList chats={chats} error={error} currentId={currentId} onOpen={onOpen} />
      </div>
    </div>
  );
}

interface SidebarProps {
  currentId: string | null;
  refreshKey: number;
  onOpen: (id: string) => void;
  onNewChat: () => void;
  newChatDisabled: boolean;
}

/** Full screen: the history stays on the left, with a large new-chat button at the bottom. */
export function ChatHistorySidebar({ currentId, refreshKey, onOpen, onNewChat, newChatDisabled }: SidebarProps) {
  const { chats, error } = useCustomerChats(refreshKey);
  return (
    <aside
      className="hidden w-[300px] shrink-0 flex-col border-r border-line bg-[#FAF8F6] md:flex"
      aria-label="Conversațiile mele"
    >
      <div className="px-5 pb-2 pt-5 text-[12px] font-bold uppercase tracking-[0.12em] text-muted">
        Conversațiile mele
      </div>
      <div className="scroll-thin flex-1 overflow-y-auto">
        <ChatList chats={chats} error={error} currentId={currentId} onOpen={onOpen} large />
      </div>
      <div className="border-t border-line p-4">
        <button
          type="button"
          onClick={onNewChat}
          disabled={newChatDisabled}
          className="flex w-full items-center justify-center gap-2.5 rounded-2xl bg-ink px-4 py-3.5 text-[15px] font-semibold text-white transition hover:bg-ruby disabled:opacity-40 disabled:hover:bg-ink"
        >
          <IPlus size={20} />
          Conversație nouă
        </button>
      </div>
    </aside>
  );
}
