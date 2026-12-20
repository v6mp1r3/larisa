import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { IArrow, IMic, ISend, Mark } from '../components/Icons';
import { CustomerHistory } from './CustomerHistory';
import { RequestPanel } from './RequestPanel';
import { UrgentBanner, useUrgentAlerts } from './urgentAlerts';
import {
  buildTicketFromSyncEvent,
  claimOperatorTicket,
  DASHBOARD_RECENT_MINUTES,
  DEPARTMENTS,
  fetchOperatorTickets,
  fetchSingleOperatorTicket,
  getFirstName,
  getInitials,
  INITIAL_AI_RESOLVED_BASE,
  INITIAL_OPERATOR_TICKETS,
  OPERATOR_CONFIG,
  refreshTicketAge,
  resolveOperatorTicket,
  sendOperatorMessage,
  subscribeToLarisaSync,
  subscribeToOperatorWebSocket,
  type DepartmentCode,
  type OperatorSession,
  type OperatorTicket,
  type TicketStatus,
  approveOperatorRequest,
  rejectOperatorRequest,
} from '../services/operatorBackend';

type NavTab =
  | 'dashboard'
  | 'waiting'
  | 'larisa_help'
  | 'conversations'
  | 'history'
  | 'departments'
  | 'stats'
  | 'settings';

type ReplyMode = 'client' | 'larisa';
type QueueFilter = 'all' | TicketStatus;

interface OperatorDashboardProps {
  session: OperatorSession;
  onLogout: () => void;
}

/* ==================== CRISP LOCAL LINE ICONS ==================== */
function SvgIcon({ children, size = 18 }: { children: React.ReactNode; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

const IconHome = () => (
  <SvgIcon>
    <path d="M3 10.5L12 3l9 7.5" />
    <path d="M5.5 9.5V20h13V9.5" />
    <path d="M9.5 20v-6h5v6" />
  </SvgIcon>
);
const IconBell = () => (
  <SvgIcon>
    <path d="M18 8a6 6 0 1 0-12 0c0 7-3 8.5-3 8.5h18s-3-1.5-3-8.5" />
    <path d="M10.3 20.5a2 2 0 0 0 3.4 0" />
  </SvgIcon>
);
const IconHelpMsg = () => (
  <SvgIcon>
    <path d="M21 14a2 2 0 0 1-2 2H8l-4 4V5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2Z" />
    <path d="M8 8h8M8 11.5h5" />
  </SvgIcon>
);
const IconChat = () => (
  <SvgIcon>
    <path d="M21 11.5a8.5 8.5 0 0 1-12.3 7.6L3 20.5l1.4-5A8.5 8.5 0 1 1 21 11.5Z" />
  </SvgIcon>
);
const IconUsers = () => (
  <SvgIcon>
    <path d="M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
    <circle cx="9" cy="7" r="3.5" />
    <path d="M22 20v-2a4 4 0 0 0-3-3.85" />
    <path d="M16 3.2a3.5 3.5 0 0 1 0 6.8" />
  </SvgIcon>
);
const IconChart = () => (
  <SvgIcon>
    <path d="M3 3v18h18" />
    <path d="m7 14 4-4 3 3 5-6" />
  </SvgIcon>
);
const IconHistory = () => (
  <SvgIcon>
    <path d="M3 12a9 9 0 1 0 3-6.7" />
    <path d="M3 4v5h5" />
    <path d="M12 7.5V12l3 2" />
  </SvgIcon>
);
const IconSettings = () => (
  <SvgIcon>
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.01a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.01a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
  </SvgIcon>
);
const IconLogout = () => (
  <SvgIcon size={15}>
    <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
    <path d="M16 17l5-5-5-5" />
    <path d="M21 12H9" />
  </SvgIcon>
);
const IconCalendar = () => (
  <SvgIcon size={15}>
    <rect x="3" y="4.5" width="18" height="16.5" rx="2.5" />
    <path d="M16 2.5v4M8 2.5v4M3 9.5h18" />
  </SvgIcon>
);
const IconClock = () => (
  <SvgIcon size={14}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7.5V12l3 2" />
  </SvgIcon>
);
const IconAlert = () => (
  <SvgIcon size={14}>
    <path d="M10.3 3.9 2.4 17.5a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
    <path d="M12 9.5v4M12 16.8h.01" />
  </SvgIcon>
);
const IconSparkles = ({ size = 14 }: { size?: number }) => (
  <SvgIcon size={size}>
    <path d="m12 3 1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6L12 3Z" />
    <path d="m19 15 .9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15Z" />
  </SvgIcon>
);
const IconCpu = () => (
  <SvgIcon size={14}>
    <rect x="6" y="6" width="12" height="12" rx="2" />
    <rect x="9.5" y="9.5" width="5" height="5" />
    <path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" />
  </SvgIcon>
);
const IconCheck = () => (
  <SvgIcon size={15}>
    <path d="M5 12.5 9.5 17 19 7.5" />
  </SvgIcon>
);
const IconMenu = () => (
  <SvgIcon size={20}>
    <path d="M4 7h16M4 12h16M4 17h16" />
  </SvgIcon>
);

/* ==================== HELPERS ==================== */
function formatRomanianDate(date: Date): string {
  const weekday = new Intl.DateTimeFormat('ro-MD', { weekday: 'long' }).format(date);
  const day = date.getDate();
  const month = new Intl.DateTimeFormat('ro-MD', { month: 'long' }).format(date);
  const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
  return `${cap(weekday)}, ${day} ${cap(month)}`;
}

function getRomanianGreeting(date: Date): string {
  const hour = date.getHours();
  if (hour >= 5 && hour < 12) return 'Bună dimineața';
  if (hour >= 12 && hour < 18) return 'Bună ziua';
  return 'Bună seara';
}

function currentTimeHHMM(): string {
  return new Date().toLocaleTimeString('ro-MD', { hour: '2-digit', minute: '2-digit' });
}

function newestFirst(a: OperatorTicket, b: OperatorTicket): number {
  return (b.updatedAt ?? '').localeCompare(a.updatedAt ?? '');
}

function getTicketSummary(ticket: OperatorTicket) {
  if (ticket.conversationSummary) {
    return ticket.conversationSummary;
  }
  const clientMsgs = ticket.messages.filter((m) => m.sender === 'client');
  const risk_level =
    ticket.fraudFlag || ticket.department === 'FRAUD'
      ? ('high' as const)
      : ticket.status === 'waiting' || ticket.status === 'larisa_help'
        ? ('medium' as const)
        : ('normal' as const);
  return {
    headline: ticket.summary,
    department: ticket.department,
    department_name:
      DEPARTMENTS.find((d) => d.code === ticket.department)?.name ?? ticket.department,
    risk_level,
    status_note:
      ticket.status === 'resolved'
        ? 'Conversație marcată ca rezolvată.'
        : ticket.status === 'active'
          ? 'Preluat de operator uman.'
          : ticket.status === 'ai'
            ? 'Gestionat automat de Larisa.'
          : `Escaladat (${ticket.confidence}% încredere).`,
    topics_discussed: [ticket.department],
    key_points: [`Mesaje de la client: ${clientMsgs.length}`],
    extracted_facts: [],
    recommended_action: ticket.quickActionLabel,
    turn_count: clientMsgs.length,
    updated_at: ticket.updatedAt ?? '',
  };
}

function statusMeta(status: TicketStatus): { label: string; badgeClass: string } {
  switch (status) {
    case 'waiting':
      return { label: 'Așteaptă', badgeClass: 'bg-[#FCE7EB] text-ruby' };
    case 'larisa_help':
      return { label: 'Larisa întreabă', badgeClass: 'bg-[#FEF3C7] text-[#B45309]' };
    case 'active':
      return { label: 'Preluat', badgeClass: 'bg-[#EEF2FF] text-[#3730A3]' };
    case 'ai':
      return { label: 'Vorbește cu Larisa', badgeClass: 'bg-[#E8F6EE] text-[#1B6B3E]' };
    case 'resolved':
      return { label: 'Rezolvat', badgeClass: 'bg-[#F3F1EE] text-muted' };
  }
}

/* ==================== MAIN COMPONENT ==================== */
export function OperatorDashboard({ session, onLogout }: OperatorDashboardProps) {
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [tickets, setTickets] = useState<OperatorTicket[]>(
    OPERATOR_CONFIG.useMock ? INITIAL_OPERATOR_TICKETS : [],
  );
  const [selectedTicketId, setSelectedTicketId] = useState<string>(
    OPERATOR_CONFIG.useMock ? INITIAL_OPERATOR_TICKETS[0].id : '',
  );

  // Conversations workspace filters & composer
  const [queueFilter, setQueueFilter] = useState<QueueFilter>('all');
  const [deptFilter, setDeptFilter] = useState<DepartmentCode | 'ALL'>('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [replyMode, setReplyMode] = useState<ReplyMode>('client');
  const [replyDraft, setReplyDraft] = useState('');
  const [sendingReply, setSendingReply] = useState(false);

  // Settings tab interactive state
  const [confidenceThreshold, setConfidenceThreshold] = useState(60);
  const [autoRoutingDepts, setAutoRoutingDepts] = useState<Record<DepartmentCode, boolean>>({
    CARD: true,
    CREDIT: true,
    TRANSFER: true,
    FRAUD: true,
    ACCOUNT: true,
    APP: true,
    HUMAN: false,
    NONE: false,
  });
  const [liveSyncEnabled, setLiveSyncEnabled] = useState(true);
  const [liveEventsCount, setLiveEventsCount] = useState(0);
  const seenLiveMessageIds = useRef(new Set<string>());
  const [backendConnected, setBackendConnected] = useState(false);
  const [ticketsLoaded, setTicketsLoaded] = useState(false);

  // Load real sessions from FastAPI backend (or fallback cleanly to initial mock tickets)
  const loadTickets = useCallback(async () => {
    const res = await fetchOperatorTickets(confidenceThreshold);
    setBackendConnected(res.connectedToBackend);
    if (res.authRequired) {
      onLogout();
      return;
    }
    setTicketsLoaded(true);
    // Connection lost: keep the last known queue under the warning, do not show it as empty.
    if (!res.connectedToBackend && !OPERATOR_CONFIG.useMock) return;
    setTickets(res.tickets);
    setSelectedTicketId((prev) =>
      res.tickets.some((t) => t.id === prev) ? prev : (res.tickets[0]?.id ?? ''),
    );
  }, [confidenceThreshold, onLogout]);

  useEffect(() => {
    void loadTickets();
  }, [loadTickets]);

  // The server did not answer when the page was opened: try again until it does.
  useEffect(() => {
    if (backendConnected || OPERATOR_CONFIG.useMock || !ticketsLoaded) return undefined;
    const t = window.setInterval(() => void loadTickets(), 5000);
    return () => window.clearInterval(t);
  }, [backendConnected, ticketsLoaded, loadTickets]);

  // Subscribe to real FastAPI WebSocket (/ws/operator) when connected to backend
  useEffect(() => {
    if (!backendConnected) return undefined;
    return subscribeToOperatorWebSocket((payload) => {
      const sessionId = payload.session?.id ?? payload.message?.session_id;
      if (!sessionId) return;
      if (payload.event === 'session_deleted') {
        // The customer deleted this chat for good: it must disappear here too.
        setTickets((prev) => prev.filter((t) => t.id !== sessionId));
        return;
      }
      void fetchSingleOperatorTicket(sessionId, confidenceThreshold).then((updated) => {
        if (!updated) return;
        setTickets((prev) => {
          const known = prev.find((t) => t.id === updated.id);
          if (!known) return [updated, ...prev];
          // Two answers can arrive in the wrong order: never go back to an older state.
          if ((known.updatedAt ?? '') > (updated.updatedAt ?? '')) return prev;
          return prev.map((t) => (t.id === updated.id ? updated : t));
        });
      });
      // Count customer messages, each once: takeovers, replies and corrections are not new messages.
      const msg = payload.message;
      if (msg?.sender === 'customer' && !seenLiveMessageIds.current.has(msg.id)) {
        seenLiveMessageIds.current.add(msg.id);
        setLiveEventsCount(seenLiveMessageIds.current.size);
      }
    }, () => void loadTickets()); // after a lost connection: load what was missed
  }, [backendConnected, confidenceThreshold, loadTickets]);

  // Keep "acum N min" and "cel mai vechi" counting while the page is open
  useEffect(() => {
    const t = window.setInterval(
      () =>
        setTickets((prev) =>
          prev
            .map(refreshTicketAge)
            // The dashboard keeps current chats. Finished ones older than an hour move to Istoric clienți.
            .filter(
              (x) =>
                OPERATOR_CONFIG.useMock ||
                x.status !== 'resolved' ||
                !x.updatedAt ||
                Date.now() - new Date(x.updatedAt).getTime() < DASHBOARD_RECENT_MINUTES * 60_000,
            ),
        ),
      15000,
    );
    return () => window.clearInterval(t);
  }, []);

  // Subscribe to same-browser BroadcastChannel fallback (used when running in mock mode)
  useEffect(() => {
    if (!liveSyncEnabled || backendConnected) return undefined;
    return subscribeToLarisaSync((event) => {
      const incoming = buildTicketFromSyncEvent(event, confidenceThreshold);
      setTickets((prev) => {
        const exists = prev.some((t) => t.id === incoming.id);
        return exists
          ? prev.map((t) => (t.id === incoming.id ? incoming : t))
          : [incoming, ...prev];
      });
      setLiveEventsCount((c) => c + 1);
    });
  }, [liveSyncEnabled, backendConnected, confidenceThreshold]);

  // Derived collections & live KPIs
  // Newest first everywhere, so that a chat that just asked for a person is seen at once.
  const waitingTickets = useMemo(
    () => tickets.filter((t) => t.status === 'waiting').sort(newestFirst),
    [tickets],
  );
  // The next one to take: possible fraud first, then whoever has waited longest.
  const nextWaiting = useMemo(
    () =>
      [...waitingTickets].sort(
        (a, b) => Number(b.fraudFlag ?? false) - Number(a.fraudFlag ?? false) || -newestFirst(a, b),
      )[0],
    [waitingTickets],
  );
  const larisaHelpTickets = useMemo(
    () => tickets.filter((t) => t.status === 'larisa_help').sort(newestFirst),
    [tickets],
  );
  const aiResolvedTickets = useMemo(
    () => tickets.filter((t) => t.status === 'resolved' && t.resolvedByAi),
    [tickets],
  );
  const recentAiTickets = useMemo(
    () =>
      tickets
        .filter((t) => t.status === 'ai' || (t.status === 'resolved' && t.resolvedByAi))
        .sort(newestFirst)
        .slice(0, 4),
    [tickets],
  );
  const allResolvedCount = useMemo(
    () => tickets.filter((t) => t.status === 'resolved').length,
    [tickets],
  );

  // Live: real counts only. The invented starting numbers are for practice mode.
  const resolvedByLarisaTotal =
    (OPERATOR_CONFIG.useMock ? INITIAL_AI_RESOLVED_BASE : 0) + aiResolvedTickets.length;
  const totalHandled = OPERATOR_CONFIG.useMock
    ? INITIAL_AI_RESOLVED_BASE + tickets.length + 5 // keeps initial ratio crisp at 84%
    : tickets.length;
  // Without a person so far: closed by Larisa, or still talking only with her.
  const withoutPerson = (t: OperatorTicket) => t.resolvedByAi || t.status === 'ai';
  const autoPct =
    totalHandled === 0
      ? '—'
      : Math.round(
          ((OPERATOR_CONFIG.useMock ? resolvedByLarisaTotal : tickets.filter(withoutPerson).length) / totalHandled) * 100,
        );
  const deptAutoPct = (dept: (typeof DEPARTMENTS)[number]): number | null => {
    if (OPERATOR_CONFIG.useMock) return dept.automationPct;
    const all = tickets.filter((t) => t.department === dept.code);
    if (all.length === 0) return null;
    return Math.round((all.filter(withoutPerson).length / all.length) * 100);
  };

  const avgLatencyMs = useMemo(() => {
    if (tickets.length === 0) return '—';
    const sum = tickets.reduce((acc, t) => acc + t.latencyMs, 0);
    return Math.round(sum / tickets.length);
  }, [tickets]);

  const oldestWaitingMin = Math.max(0, ...waitingTickets.map((t) => t.createdAgoMin));
  const alerts = useUrgentAlerts(waitingTickets, ticketsLoaded);

  const selectedTicket =
    tickets.find((t) => t.id === selectedTicketId) ?? tickets[0] ?? null;

  const filteredConversations = useMemo(() => {
    const found = tickets.filter((t) => {
      if (queueFilter !== 'all' && t.status !== queueFilter) return false;
      if (deptFilter !== 'ALL' && t.department !== deptFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hay = `${t.clientName} ${t.summary} ${t.rawTranscript} ${t.intent} ${t.department}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    // The chat with the newest message is always on top, also after a refresh. Urgent ones have their own tab.
    return found.sort(newestFirst);
  }, [tickets, queueFilter, deptFilter, searchQuery]);

  /* ==================== TICKET ACTIONS ==================== */
  const openTicketInConversations = (ticketId: string, mode: ReplyMode = 'client', claim = false) => {
    setSelectedTicketId(ticketId);
    setReplyMode(mode);
    setQueueFilter('all');
    setDeptFilter('ALL');
    setActiveTab('conversations');
    setMobileNavOpen(false);

    if (claim) {
      const targetTicket = tickets.find((t) => t.id === ticketId);
      if (targetTicket) {
        void claimOperatorTicket(targetTicket);
      }
      setTickets((prev) =>
        prev.map((t) => {
          if (t.id !== ticketId || t.status === 'resolved') return t;
          if (t.status === 'active') return t;
          return {
            ...t,
            status: 'active',
            assignedOperator: session.name,
            messages: [
              ...t.messages,
              {
                id: `sys-claim-${Date.now()}`,
                sender: 'system',
                text: `${session.name} a preluat conversația.`,
                time: currentTimeHHMM(),
              },
            ],
          };
        }),
      );
    }
  };

  const handleTakeNextClient = () => {
    const next = nextWaiting ?? larisaHelpTickets[0] ?? tickets.find((t) => t.status === 'active');
    if (next) {
      openTicketInConversations(next.id, 'client', false); // a preview: taking over needs its own click
    } else {
      setActiveTab('conversations');
    }
  };

  // The operator decides a request that Larisa prepared. The server tells the customer, then we reload the ticket.
  const refreshTicket = async (ticketId: string) => {
    const updated = await fetchSingleOperatorTicket(ticketId, confidenceThreshold);
    if (updated) setTickets((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
  };
  const handleApproveRequest = async (ticketId: string, requestId: string) => {
    await approveOperatorRequest(requestId);
    await refreshTicket(ticketId);
  };
  const handleRejectRequest = async (ticketId: string, requestId: string, note: string) => {
    await rejectOperatorRequest(requestId, note);
    await refreshTicket(ticketId);
  };

  const handleMarkResolved = (ticketId: string) => {
    const targetTicket = tickets.find((t) => t.id === ticketId);
    if (targetTicket) {
      void resolveOperatorTicket(targetTicket);
    }
    setTickets((prev) =>
      prev.map((t) => {
        if (t.id !== ticketId || t.status === 'resolved') return t;
        return {
          ...t,
          status: 'resolved',
          timeLabel: 'chiar acum',
          messages: [
            ...t.messages,
            {
              id: `sys-res-${Date.now()}`,
              sender: 'system',
              text: `Conversație marcată rezolvată de ${session.name}.`,
              time: currentTimeHHMM(),
            },
          ],
        };
      }),
    );
  };

  const handleSendReply = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedTicket || !replyDraft.trim() || sendingReply) return;
    if (selectedTicket.status === 'waiting') return; // answering is only possible after taking the chat

    const text = replyDraft.trim();
    setReplyDraft('');
    setSendingReply(true);
    const time = currentTimeHHMM();
    const targetId = selectedTicket.id;

    try {
      const res = await sendOperatorMessage(selectedTicket, replyMode, text);
      setTickets((prev) =>
        prev.map((t) => {
          if (t.id !== targetId) return t;
          const appended =
            replyMode === 'client'
              ? [
                  {
                    id: `op-${Date.now()}`,
                    sender: 'operator' as const,
                    text,
                    time,
                  },
                ]
              : [
                  {
                    id: `op-l-${Date.now()}`,
                    sender: 'operator_to_larisa' as const,
                    text,
                    time,
                  },
                  ...(res.larisaRelay
                    ? [
                        {
                          id: `l-relay-${Date.now() + 1}`,
                          sender: 'larisa' as const,
                          text: res.larisaRelay,
                          time,
                        },
                      ]
                    : []),
                ];

          return {
            ...t,
            status: t.status === 'resolved' ? 'resolved' : 'active',
            assignedOperator: t.assignedOperator ?? session.name,
            messages: [...t.messages, ...appended],
          };
        }),
      );
    } finally {
      setSendingReply(false);
    }
  };

  const now = new Date();
  const dateLabel = formatRomanianDate(now);
  const greeting = getRomanianGreeting(now);
  const firstName = getFirstName(session.name);
  const operatorInitials = getInitials(session.name);

  const navItems: Array<{
    id: NavTab;
    label: string;
    icon: React.ReactNode;
    badge?: number;
    badgeTone?: 'ruby' | 'amber';
  }> = [
    { id: 'dashboard', label: 'Dashboard', icon: <IconHome /> },
    {
      id: 'waiting',
      label: 'Așteaptă operator',
      icon: <IconBell />,
      badge: waitingTickets.length,
      badgeTone: 'ruby',
    },
    {
      id: 'larisa_help',
      label: 'Larisa întreabă',
      icon: <IconHelpMsg />,
      badge: larisaHelpTickets.length,
      badgeTone: 'amber',
    },
    { id: 'conversations', label: 'Conversații', icon: <IconChat /> },
    { id: 'history', label: 'Istoric clienți', icon: <IconHistory /> },
    { id: 'departments', label: 'Departamente', icon: <IconUsers /> },
    { id: 'stats', label: 'Statistici AI', icon: <IconChart /> },
    { id: 'settings', label: 'Setări', icon: <IconSettings /> },
  ];

  const primaryEscalation = larisaHelpTickets[0] ?? null;

  return (
    <div className="flex min-h-screen bg-warm text-ink">
      {/* Mobile Sidebar Backdrop */}
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-40 bg-ink/35 lg:hidden"
          onClick={() => setMobileNavOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* ==================== LEFT SIDEBAR ==================== */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[256px] shrink-0 flex-col border-r border-line bg-white transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileNavOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Navigare Portal Operator"
      >
        {/* Brand Lockup */}
        <div className="px-5 py-5">
          <div className="flex items-center gap-3">
            <Mark size={36} />
            <div>
              <div className="f-head text-[19px] font-bold leading-none text-ink">Nistru Banca</div>
              <div className="mt-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
                Portal Operator
              </div>
            </div>
          </div>
        </div>

        {/* Embroidered .ie-strip divider */}
        <div className="border-y border-ruby/20 bg-white py-[2px]">
          <div className="ie-strip w-full" aria-hidden="true" />
        </div>

        {/* Navigation Links */}
        <nav className="mt-4 flex-1 space-y-1 px-2.5" aria-label="Secțiuni consolă">
          {navItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setActiveTab(item.id);
                  setMobileNavOpen(false);
                }}
                className={`relative flex w-full items-center justify-between rounded-[10px] px-3.5 py-2.5 text-left text-[14px] transition ${
                  active
                    ? 'bg-[#FDF1F3] font-semibold text-ruby'
                    : 'font-medium text-[#2B2B30] hover:bg-warm hover:text-ink'
                }`}
              >
                {active && (
                  <span
                    className="absolute bottom-1.5 left-0 top-1.5 w-[3px] rounded-r-full bg-ruby"
                    aria-hidden="true"
                  />
                )}
                <span className="flex items-center gap-3">
                  <span className={active ? 'text-ruby' : 'text-muted'}>{item.icon}</span>
                  <span>{item.label}</span>
                </span>
                {item.badge !== undefined && item.badge > 0 && (
                  <span
                    className={`inline-flex h-5 min-w-[20px] items-center justify-center rounded-full px-1.5 text-[11.5px] font-bold ${
                      item.badgeTone === 'amber'
                        ? 'bg-[#FEF3C7] text-[#B45309]'
                        : 'urgent-badge bg-ruby text-white'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Bottom Operator Profile + Ieșire */}
        <div className="border-t border-line px-4 py-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line bg-cream text-[12.5px] font-bold text-ruby">
                {operatorInitials}
              </div>
              <div className="min-w-0">
                <div className="truncate text-[13.5px] font-semibold leading-tight text-ink">
                  {session.name}
                </div>
                <div className="mt-0.5 text-[11.5px] leading-tight text-muted">Operator principal</div>
              </div>
            </div>
            <button
              type="button"
              onClick={onLogout}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2 py-1.5 text-[12.5px] font-medium text-muted transition hover:bg-warm hover:text-ruby"
              title="Ieșire din portal"
            >
              <IconLogout />
              <span>Ieșire</span>
            </button>
          </div>
        </div>
      </aside>

      {/* ==================== MAIN CONTENT AREA ==================== */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Compact Mobile Top Bar */}
        <div className="flex items-center justify-between border-b border-line bg-white px-4 py-3 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            className="rounded-lg border border-line p-2 text-ink"
            aria-label="Deschide meniul"
          >
            <IconMenu />
          </button>
          <div className="flex items-center gap-2">
            <Mark size={24} />
            <span className="f-head text-[16px] font-bold">Portal Operator</span>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="text-[12.5px] font-semibold text-muted hover:text-ruby"
          >
            Ieșire
          </button>
        </div>

        <main className="flex-1 overflow-y-auto px-5 py-6 sm:px-8 lg:px-10 lg:py-9">
          <div className="mx-auto max-w-[1200px]">
            <UrgentBanner waiting={waitingTickets} alerts={alerts} onTake={handleTakeNextClient} />
            {/* ============================================================
                TAB 1: DASHBOARD (1:1 MATCH TO MOCKUP)
               ============================================================ */}
            {activeTab === 'dashboard' && (
              <div>
                {/* Header Greeting + Date Pill + Preia următorul client */}
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <h1 className="f-head text-[30px] font-bold leading-tight text-ink sm:text-[34px]">
                      {greeting}, {firstName}
                    </h1>
                    <p className="mt-1 text-[14px] text-muted">
                      {dateLabel} · Chișinău
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-3">
                    <div className="inline-flex items-center gap-2 rounded-[10px] border border-line bg-white px-4 py-2.5 text-[13.5px] font-medium text-ink shadow-[0_2px_6px_rgba(11,11,13,0.03)]">
                      <span className="text-muted">
                        <IconCalendar />
                      </span>
                      <span>{dateLabel}</span>
                    </div>

                    <button
                      type="button"
                      onClick={handleTakeNextClient}
                      className="inline-flex items-center gap-2 rounded-[10px] bg-ruby px-5 py-2.5 text-[14px] font-semibold text-white shadow-[0_8px_20px_-10px_rgba(166,16,43,0.65)] transition hover:bg-[#8D0D25]"
                    >
                      <span>Deschide următorul client</span>
                      <IArrow size={16} />
                    </button>
                  </div>
                </div>

                {ticketsLoaded && !backendConnected && !OPERATOR_CONFIG.useMock && (
                  <div className="mt-5 rounded-[12px] border border-[#F5DFA6] bg-[#FFFBEB] px-4 py-3 text-[13.5px] text-[#B45309]">
                    Fără conexiune la server. Cifrele de mai jos nu sunt actualizate.
                  </div>
                )}

                {/* 4 KPI Cards Row */}
                <div className="mt-7 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                  <div className="rounded-[16px] border border-line bg-white p-5 shadow-[0_8px_24px_-18px_rgba(11,11,13,0.12)]">
                    <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-ruby">
                      Așteaptă operator
                    </div>
                    <div className="f-head mt-2.5 text-[36px] font-extrabold leading-none text-ruby">
                      {waitingTickets.length}
                    </div>
                    <div className="mt-3 flex items-center gap-1.5 text-[12.5px] text-muted">
                      <IconClock />
                      <span>
                        {waitingTickets.length > 0
                          ? `Cel mai vechi: ${oldestWaitingMin} min`
                          : 'Coada este liberă'}
                      </span>
                    </div>
                  </div>

                  <div className="rounded-[16px] border border-line bg-white p-5 shadow-[0_8px_24px_-18px_rgba(11,11,13,0.12)]">
                    <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-[#B45309]">
                      Larisa cere ajutor
                    </div>
                    <div className="f-head mt-2.5 text-[36px] font-extrabold leading-none text-[#C25E00]">
                      {larisaHelpTickets.length}
                    </div>
                    <div className="mt-3 flex items-center gap-1.5 text-[12.5px] text-[#B45309]">
                      <IconAlert />
                      <span>Încredere sub {confidenceThreshold}%</span>
                    </div>
                  </div>

                  <div className="rounded-[16px] border border-line bg-white p-5 shadow-[0_8px_24px_-18px_rgba(11,11,13,0.12)]">
                    <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-muted">
                      Rezolvate de Larisa
                    </div>
                    <div className="f-head mt-2.5 text-[36px] font-extrabold leading-none text-ink">
                      {resolvedByLarisaTotal}
                    </div>
                    <div className="mt-3 flex items-center gap-1.5 text-[12.5px] text-muted">
                      <IconSparkles />
                      <span>{autoPct}% automat</span>
                    </div>
                  </div>

                  <div className="rounded-[16px] border border-line bg-white p-5 shadow-[0_8px_24px_-18px_rgba(11,11,13,0.12)]">
                    <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-muted">
                      Timp mediu AI
                    </div>
                    <div className="f-head mt-2.5 text-[36px] font-extrabold leading-none text-ink">
                      {avgLatencyMs} ms
                    </div>
                    <div className="mt-3 flex items-center gap-1.5 text-[12.5px] text-muted">
                      <IconCpu />
                      <span>Procesare locală</span>
                    </div>
                  </div>
                </div>

                {/* 3 Lower Cards Row */}
                <div className="mt-5 grid grid-cols-1 items-stretch gap-5 lg:grid-cols-3">
                  {/* Card 1: Așteaptă operator */}
                  <section className="flex flex-col rounded-[18px] border border-line bg-white p-6 shadow-[0_14px_34px_-24px_rgba(11,11,13,0.14)]">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <h2 className="f-head text-[18px] font-bold text-ink">Așteaptă operator</h2>
                        <span className="inline-flex h-6 min-w-[24px] items-center justify-center rounded-full bg-[#F3F1EE] px-2 text-[12px] font-semibold text-muted">
                          {waitingTickets.length}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => setActiveTab('waiting')}
                        className="text-[13px] font-semibold text-ruby hover:underline"
                      >
                        Vezi toate
                      </button>
                    </div>

                    <div className="mt-4 divide-y divide-line">
                      {waitingTickets.length === 0 ? (
                        <div className="py-10 text-center text-[13.5px] text-muted">
                          Toți clienții din coadă au fost preluați.
                        </div>
                      ) : (
                        waitingTickets.slice(0, 4).map((ticket) => (
                          <div key={ticket.id} className="flex items-center justify-between gap-3 py-4 first:pt-2 last:pb-1">
                            <div className="flex min-w-0 items-start gap-3">
                              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#F3F1EE] text-[12.5px] font-bold text-[#374151]">
                                {ticket.initials}
                              </div>
                              <div className="min-w-0">
                                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                                  <span className="text-[14.5px] font-semibold text-ink">
                                    {ticket.clientName}
                                  </span>
                                  {ticket.fraudFlag ? (
                                    <span className="rounded bg-ruby px-1.5 py-0.5 f-mono text-[10px] font-semibold text-white">
                                      FRAUDĂ
                                    </span>
                                  ) : (
                                    ticket.liveFromPublicSite && (
                                      <span className="rounded bg-[#FCE7EB] px-1.5 py-0.5 f-mono text-[10px] font-semibold text-ruby">
                                        LIVE
                                      </span>
                                    )
                                  )}
                                </div>
                                <div className="text-[12px] text-muted">
                                  {ticket.department} · {ticket.timeLabel}
                                </div>
                                <p className="mt-1 line-clamp-2 text-[13px] leading-snug text-[#374151]">
                                  {ticket.summary}
                                </p>
                              </div>
                            </div>
                            <div className="flex shrink-0 gap-2">
                              <button
                                type="button"
                                onClick={() => openTicketInConversations(ticket.id, 'client', false)}
                                className="rounded-[10px] border border-line px-3.5 py-1.5 text-[13px] font-semibold text-ink transition hover:bg-warm"
                              >
                                Vezi
                              </button>
                              <button
                                type="button"
                                onClick={() => openTicketInConversations(ticket.id, 'client', true)}
                                className="rounded-[10px] border border-ruby/65 px-4 py-1.5 text-[13px] font-semibold text-ruby transition hover:bg-ruby hover:text-white"
                              >
                                Preia
                              </button>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  </section>

                  {/* Card 2: Larisa cere ajutor */}
                  <section className="flex flex-col rounded-[18px] border border-line bg-white p-6 shadow-[0_14px_34px_-24px_rgba(11,11,13,0.14)]">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="f-head text-[18px] font-bold text-ink">Larisa cere ajutor</h2>
                      <span className="rounded-full bg-[#FEF3C7] px-3 py-1 text-[12px] font-semibold text-[#B45309]">
                        {larisaHelpTickets.length} în așteptare
                      </span>
                    </div>

                    {primaryEscalation ? (
                      <div className="mt-5 rounded-[14px] border border-[#F5DFA6] bg-[#FFFBEB] p-5">
                        <div className="flex items-center gap-1.5 text-[12.5px] font-semibold text-[#C25E00]">
                          <IconSparkles size={14} />
                          <span>Larisa AI · Escaladare</span>
                        </div>

                        <p className="mt-2.5 text-[14px] leading-relaxed text-ink">
                          {primaryEscalation.larisaQuestion ??
                            `${primaryEscalation.normalizedText} (încredere ${primaryEscalation.confidence}%). Ce răspuns transmit clientului?`}
                        </p>

                        <div className="mt-4 flex flex-wrap gap-2.5">
                          <button
                            type="button"
                            onClick={() =>
                              openTicketInConversations(primaryEscalation.id, 'larisa', false)
                            }
                            className="rounded-[10px] border border-line bg-white px-4 py-2 text-[13px] font-semibold text-ink transition hover:border-ink"
                          >
                            Răspunde lui Larisa
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              openTicketInConversations(primaryEscalation.id, 'client', true)
                            }
                            className="rounded-[10px] bg-ink px-4 py-2 text-[13px] font-semibold text-white transition hover:bg-[#26262b]"
                          >
                            Preia chat
                          </button>
                        </div>

                        <div className="mt-4 text-[12px] text-[#9A6B26]">
                          Client: {primaryEscalation.clientName} · Conversație activă de{' '}
                          {primaryEscalation.larisaActiveMin ?? primaryEscalation.createdAgoMin} min
                        </div>
                      </div>
                    ) : (
                      <div className="mt-5 flex flex-1 flex-col items-center justify-center rounded-[14px] border border-dashed border-line bg-warm/60 p-6 text-center text-[13.5px] text-muted">
                        <p>Nicio escaladare deschisă de la Larisa în acest moment.</p>
                      </div>
                    )}
                  </section>

                  {/* Card 3: Activitate recentă AI */}
                  <section className="flex flex-col rounded-[18px] border border-line bg-white p-6 shadow-[0_14px_34px_-24px_rgba(11,11,13,0.14)]">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="f-head text-[18px] font-bold text-ink">Activitate recentă AI</h2>
                      <button
                        type="button"
                        onClick={() => {
                          setQueueFilter('all');
                          setDeptFilter('ALL');
                          setActiveTab('conversations');
                        }}
                        className="text-[13px] font-semibold text-ruby hover:underline"
                      >
                        Vezi tot istoricul
                      </button>
                    </div>

                    <div className="mt-4 divide-y divide-line">
                      {/* Chats that need a person now come first, in red. Opening one is a preview only. */}
                      {waitingTickets.slice(0, 3).map((item) => (
                        <button
                          key={`urgent-${item.id}`}
                          type="button"
                          onClick={() => openTicketInConversations(item.id, 'client', false)}
                          className="-mx-2 mb-1 flex w-[calc(100%+1rem)] items-center justify-between gap-3 rounded-[12px] border border-ruby/40 bg-[#FCE7EB] px-3 py-3 text-left transition hover:bg-[#F9D5DB]"
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="truncate text-[14.5px] font-semibold text-ink">
                                {item.clientName}
                              </span>
                              <span className="urgent-badge rounded bg-ruby px-1.5 py-0.5 f-mono text-[10px] font-bold text-white">
                                URGENT
                              </span>
                            </div>
                            <div className="mt-1 truncate text-[12.5px] text-ruby">
                              Cere un operator · {item.timeLabel}
                            </div>
                          </div>
                          <span className="shrink-0 text-[12.5px] font-semibold text-ruby">Vezi →</span>
                        </button>
                      ))}
                      {waitingTickets.length > 3 && (
                        <div className="py-2 text-center text-[12.5px] font-semibold text-ruby">
                          și încă {waitingTickets.length - 3} în așteptare
                        </div>
                      )}
                      {recentAiTickets.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => openTicketInConversations(item.id, 'client', false)}
                          className="flex w-full items-center justify-between gap-3 py-4 text-left transition first:pt-2 last:pb-1 hover:opacity-80"
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="truncate text-[14.5px] font-semibold text-ink">
                                {item.summary}
                              </span>
                              {item.liveFromPublicSite && (
                                <span className="rounded bg-[#FCE7EB] px-1.5 py-0.5 f-mono text-[10px] font-semibold text-ruby">
                                  LIVE
                                </span>
                              )}
                            </div>
                            <div className="mt-1 text-[12.5px] text-muted">
                              {item.status === 'ai' ? 'Vorbește cu Larisa' : 'Rezolvat automat'} · {item.timeLabel}
                            </div>
                          </div>
                          <span className="shrink-0 rounded-full bg-[#F3F1EE] px-2.5 py-1 f-mono text-[12px] font-medium text-muted">
                            {item.confidence}%
                          </span>
                        </button>
                      ))}
                    </div>
                  </section>
                </div>
              </div>
            )}

            {/* ============================================================
                TAB 2: AȘTEAPTĂ OPERATOR
               ============================================================ */}
            {activeTab === 'waiting' && (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h1 className="f-head text-[28px] font-bold text-ink">Așteaptă operator</h1>
                    <p className="mt-1 text-[14px] text-muted">
                      Solicitări prioritare transferate de Larisa către echipa umană.
                    </p>
                  </div>
                  {waitingTickets.length > 0 && (
                    <button
                      type="button"
                      onClick={handleTakeNextClient}
                      className="inline-flex items-center gap-2 rounded-[10px] bg-ruby px-4 py-2.5 text-[13.5px] font-semibold text-white hover:bg-[#8D0D25]"
                    >
                      <span>Deschide următorul client</span>
                      <IArrow size={15} />
                    </button>
                  )}
                </div>

                <div className="mt-6 space-y-3">
                  {waitingTickets.length === 0 ? (
                    <div className="rounded-[18px] border border-line bg-white p-10 text-center text-[14px] text-muted">
                      Nu există clienți în așteptare. Toate solicitările curente au fost preluate.
                    </div>
                  ) : (
                    waitingTickets.map((ticket) => (
                      <div
                        key={ticket.id}
                        className="flex flex-wrap items-center justify-between gap-4 rounded-[16px] border-2 border-ruby bg-[#FDF1F3] p-5 shadow-[0_8px_24px_-18px_rgba(166,16,43,0.45)]"
                      >
                        <div className="flex min-w-0 items-start gap-3.5">
                          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#F3F1EE] text-[13px] font-bold text-[#374151]">
                            {ticket.initials}
                          </div>
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-[15.5px] font-semibold text-ink">
                                {ticket.clientName}
                              </span>
                              <span className="rounded-full bg-[#FCE7EB] px-2.5 py-0.5 f-mono text-[11px] font-semibold text-ruby">
                                {ticket.department}
                              </span>
                              <span className="f-mono text-[11.5px] text-muted">
                                {ticket.confidence}% · {ticket.latencyMs} ms
                              </span>
                              <span className="text-[12px] text-muted">· {ticket.timeLabel}</span>
                            </div>
                            <p className="mt-1 text-[14px] text-ink">{ticket.summary}</p>
                            <p className="mt-1 f-mono text-[12px] text-muted">
                              RO literară: {ticket.normalizedText}
                            </p>
                            {ticket.conversationSummary && (
                              <p className="mt-1.5 text-[12.5px] font-medium text-[#374151]">
                                Rezumat: {ticket.conversationSummary.status_note}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => openTicketInConversations(ticket.id, 'client', false)}
                            className="rounded-[10px] border border-ruby/65 bg-white px-4 py-2 text-[13.5px] font-semibold text-ruby transition hover:bg-[#FDF1F3]"
                          >
                            Vezi conversația
                          </button>
                          <button
                            type="button"
                            onClick={() => openTicketInConversations(ticket.id, 'client', true)}
                            className="rounded-[10px] bg-ruby px-4 py-2 text-[13.5px] font-semibold text-white transition hover:bg-[#8D0D25]"
                          >
                            Preia conversația
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {/* ============================================================
                TAB 3: LARISA ÎNTREABĂ
               ============================================================ */}
            {activeTab === 'larisa_help' && (
              <div>
                <h1 className="f-head text-[28px] font-bold text-ink">Larisa întreabă</h1>
                <p className="mt-1 text-[14px] text-muted">
                  Conversații unde încrederea modelului local este sub pragul de {confidenceThreshold}%.
                </p>

                <div className="mt-6 space-y-4">
                  {larisaHelpTickets.length === 0 ? (
                    <div className="rounded-[18px] border border-line bg-white p-10 text-center text-[14px] text-muted">
                      Larisa nu are întrebări în așteptare.
                    </div>
                  ) : (
                    larisaHelpTickets.map((ticket) => (
                      <div
                        key={ticket.id}
                        className="rounded-[18px] border border-[#F5DFA6] bg-[#FFFBEB] p-6 shadow-[0_8px_24px_-18px_rgba(11,11,13,0.08)]"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-[12.5px] font-semibold text-[#C25E00]">
                            <IconSparkles size={14} />
                            Larisa AI · Escaladare ({ticket.confidence}% încredere)
                          </span>
                          <span className="rounded-full bg-white px-2.5 py-0.5 f-mono text-[11.5px] font-medium text-[#9A6B26]">
                            {ticket.department} · {ticket.latencyMs} ms
                          </span>
                        </div>
                        <p className="mt-3 text-[15px] font-medium text-ink">
                          {ticket.larisaQuestion ?? ticket.summary}
                        </p>
                        <p className="mt-2 f-mono text-[12.5px] text-[#7C5A24]">
                          STT brut: „{ticket.rawTranscript}”
                        </p>
                        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                          <span className="text-[12.5px] text-[#9A6B26]">
                            Client: {ticket.clientName} · {ticket.timeLabel}
                          </span>
                          <div className="flex flex-wrap gap-2.5">
                            <button
                              type="button"
                              onClick={() => openTicketInConversations(ticket.id, 'larisa', false)}
                              className="rounded-[10px] border border-line bg-white px-4 py-2 text-[13px] font-semibold text-ink hover:border-ink"
                            >
                              Răspunde lui Larisa
                            </button>
                            <button
                              type="button"
                              onClick={() => openTicketInConversations(ticket.id, 'client', true)}
                              className="rounded-[10px] bg-ink px-4 py-2 text-[13px] font-semibold text-white hover:bg-[#26262b]"
                            >
                              Preia chat
                            </button>
                          </div>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {/* ============================================================
                TAB 4: CONVERSAȚII (FULL INTERACTIVE WORKSPACE)
               ============================================================ */}
            {activeTab === 'conversations' && (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h1 className="f-head text-[28px] font-bold text-ink">Conversații</h1>
                    <p className="mt-1 text-[13.5px] text-muted">
                      Inspectează transcrierea STT locală, instruiește-o pe Larisa sau răspunde direct clientului.
                    </p>
                  </div>
                  {deptFilter !== 'ALL' && (
                    <button
                      type="button"
                      onClick={() => setDeptFilter('ALL')}
                      className="rounded-full border border-ruby/40 bg-[#FDF1F3] px-3 py-1 text-[12.5px] font-semibold text-ruby"
                    >
                      Departament: {deptFilter} ×
                    </button>
                  )}
                </div>

                {/* Filter Bar */}
                <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap gap-1.5">
                    {(
                      [
                        ['all', `Toate (${tickets.length})`],
                        ['waiting', `Așteaptă (${waitingTickets.length})`],
                        ['larisa_help', `Larisa întreabă (${larisaHelpTickets.length})`],
                        ['active', `Active (${tickets.filter((t) => t.status === 'active').length})`],
                        ['ai', `Cu Larisa (${tickets.filter((t) => t.status === 'ai').length})`],
                        ['resolved', `Rezolvate (${allResolvedCount})`],
                      ] as Array<[QueueFilter, string]>
                    ).map(([key, label]) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setQueueFilter(key)}
                        className={`rounded-full px-3.5 py-1.5 text-[12.5px] font-semibold transition ${
                          queueFilter === key
                            ? 'bg-ink text-white'
                            : 'border border-line bg-white text-muted hover:text-ink'
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>

                  <input
                    type="search"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Caută client, mesaj sau intenție…"
                    className="w-full rounded-[10px] border border-line bg-white px-3.5 py-2 text-[13.5px] text-ink placeholder:text-muted/70 focus:border-ruby focus:outline-none sm:w-[260px]"
                  />
                </div>

                {/* 3-Column Interactive Workspace */}
                <div className="mt-5 grid grid-cols-1 gap-4 xl:grid-cols-[280px_minmax(0,1fr)_300px]">
                  {/* Queue List */}
                  <div className="max-h-[620px] overflow-y-auto rounded-[16px] border border-line bg-white p-2.5">
                    {filteredConversations.length === 0 ? (
                      <div className="p-6 text-center text-[13px] text-muted">
                        Nicio conversație pentru filtrul curent.
                      </div>
                    ) : (
                      <div className="space-y-1.5">
                        {filteredConversations.map((t) => {
                          const selected = selectedTicket?.id === t.id;
                          const sm = statusMeta(t.status);
                          return (
                            <button
                              key={t.id}
                              type="button"
                              onClick={() => setSelectedTicketId(t.id)}
                              className={`w-full rounded-[12px] border p-3 text-left transition ${
                                t.status === 'waiting'
                                  ? `border-ruby bg-[#FCE7EB] ${selected ? 'ring-2 ring-ruby/40' : 'hover:bg-[#F9D5DB]'}`
                                  : selected
                                    ? 'border-ruby/50 bg-[#FDF1F3]'
                                    : 'border-transparent hover:bg-warm'
                              }`}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="truncate text-[13.5px] font-semibold text-ink">
                                  {t.clientName}
                                </span>
                                <span
                                  className={`shrink-0 rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${sm.badgeClass}`}
                                >
                                  {sm.label}
                                </span>
                              </div>
                              <p className="mt-1 line-clamp-2 text-[12.5px] text-muted">
                                {t.summary}
                              </p>
                              <div className="mt-1.5 flex items-center justify-between f-mono text-[11px] text-muted">
                                <span>{t.department}</span>
                                <span>{t.timeLabel}</span>
                                <span>{t.confidence}%</span>
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* Center Chat Thread & Dual-Mode Composer */}
                  {selectedTicket ? (
                    <div className="flex h-[620px] flex-col rounded-[16px] border border-line bg-white">
                      {/* Thread Header */}
                      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#F3F1EE] text-[12px] font-bold text-[#374151]">
                            {selectedTicket.initials}
                          </div>
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-[15px] font-semibold text-ink">
                                {selectedTicket.clientName}
                              </span>
                              <span
                                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                                  statusMeta(selectedTicket.status).badgeClass
                                }`}
                              >
                                {statusMeta(selectedTicket.status).label}
                              </span>
                            </div>
                            <div className="text-[12px] text-muted">
                              Departament {selectedTicket.department} · {selectedTicket.timeLabel}
                              {selectedTicket.assignedOperator
                                ? ` · Preluat de ${selectedTicket.assignedOperator}`
                                : ''}
                            </div>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          {(selectedTicket.status === 'waiting' ||
                            selectedTicket.status === 'ai' ||
                            selectedTicket.status === 'larisa_help') && (
                            <button
                              type="button"
                              onClick={() =>
                                openTicketInConversations(selectedTicket.id, 'client', true)
                              }
                              className="rounded-[10px] border border-ruby/65 px-3.5 py-1.5 text-[12.5px] font-semibold text-ruby transition hover:bg-ruby hover:text-white"
                            >
                              Preia conversația
                            </button>
                          )}
                          {selectedTicket.status !== 'resolved' && (
                            <button
                              type="button"
                              onClick={() => handleMarkResolved(selectedTicket.id)}
                              className="inline-flex items-center gap-1.5 rounded-[10px] bg-ink px-3.5 py-1.5 text-[12.5px] font-semibold text-white transition hover:bg-[#26262b]"
                            >
                              <IconCheck />
                              <span>Marchează rezolvat</span>
                            </button>
                          )}
                        </div>
                      </div>

                      {/* Messages Log */}
                      <div className="scroll-thin flex-1 space-y-3 overflow-y-auto bg-warm/45 p-5">
                        {selectedTicket.messages.map((m) => {
                          if (m.sender === 'system') {
                            return (
                              <div key={m.id} className="text-center">
                                <span className="inline-block rounded-full border border-line bg-white px-3 py-1 text-[11.5px] text-muted">
                                  {m.text} · {m.time}
                                </span>
                              </div>
                            );
                          }

                          if (m.sender === 'client') {
                            return (
                              <div key={m.id} className="flex flex-col items-start">
                                <div className="max-w-[85%] rounded-[14px] rounded-tl-[4px] border border-line bg-white px-4 py-2.5 text-[13.8px] text-ink">
                                  {m.voice && (
                                    <span className="mr-1.5 inline-block align-[-2px] text-ruby">
                                      <IMic size={13} />
                                    </span>
                                  )}
                                  {m.text}
                                </div>
                                <span className="mt-1 text-[11px] text-muted">
                                  {selectedTicket.clientName} · {m.time}
                                </span>
                              </div>
                            );
                          }

                          if (m.sender === 'larisa') {
                            return (
                              <div key={m.id} className="flex flex-col items-start">
                                <div className="max-w-[85%] rounded-[14px] rounded-tl-[4px] border border-ruby/15 bg-[#FDF1F3] px-4 py-2.5 text-[13.8px] text-ink">
                                  <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-ruby">
                                    Larisa AI
                                  </div>
                                  {m.text}
                                </div>
                                <span className="mt-1 text-[11px] text-muted">Larisa · {m.time}</span>
                              </div>
                            );
                          }

                          if (m.sender === 'operator_to_larisa') {
                            return (
                              <div key={m.id} className="flex flex-col items-end">
                                <div className="max-w-[85%] rounded-[14px] rounded-tr-[4px] border border-[#F5DFA6] bg-[#FFFBEB] px-4 py-2.5 text-[13.8px] text-ink">
                                  <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-[#B45309]">
                                    Instrucțiune către Larisa
                                  </div>
                                  {m.text}
                                </div>
                                <span className="mt-1 text-[11px] text-muted">
                                  {session.name} · {m.time}
                                </span>
                              </div>
                            );
                          }

                          return (
                            <div key={m.id} className="flex flex-col items-end">
                              <div className="max-w-[85%] rounded-[14px] rounded-tr-[4px] bg-ink px-4 py-2.5 text-[13.8px] text-white">
                                {m.text}
                              </div>
                              <span className="mt-1 text-[11px] text-muted">
                                {session.name} (direct către client) · {m.time}
                              </span>
                            </div>
                          );
                        })}
                      </div>

                      {/* Requests that Larisa prepared: the operator confirms them or not */}
                      {selectedTicket.requests && selectedTicket.requests.length > 0 && (
                        <RequestPanel
                          requests={selectedTicket.requests}
                          onApprove={(id) => handleApproveRequest(selectedTicket.id, id)}
                          onReject={(id, note) => handleRejectRequest(selectedTicket.id, id, note)}
                        />
                      )}

                      {/* Dual-Mode Composer */}
                      {selectedTicket.status === 'waiting' && (
                        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ruby/25 bg-[#FDF1F3] px-4 py-3">
                          <span className="text-[13px] font-medium text-ruby">
                            Previzualizare: conversația nu este preluată. Preia-o ca să poți scrie clientului.
                          </span>
                          <button
                            type="button"
                            onClick={() => openTicketInConversations(selectedTicket.id, 'client', true)}
                            className="rounded-[10px] bg-ruby px-4 py-2 text-[13px] font-bold text-white transition hover:bg-[#8D0D25]"
                          >
                            Preia conversația
                          </button>
                        </div>
                      )}
                      <form
                        onSubmit={(e) => void handleSendReply(e)}
                        className={`border-t border-line p-3.5 ${
                          selectedTicket.status === 'waiting' ? 'pointer-events-none opacity-45' : ''
                        }`}
                        aria-disabled={selectedTicket.status === 'waiting'}
                      >
                        <div className="mb-2.5 flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setReplyMode('client')}
                            className={`rounded-full px-3 py-1 text-[12px] font-semibold transition ${
                              replyMode === 'client'
                                ? 'bg-ink text-white'
                                : 'bg-[#F3F1EE] text-muted hover:text-ink'
                            }`}
                          >
                            Trimite clientului
                          </button>
                          <button
                            type="button"
                            onClick={() => setReplyMode('larisa')}
                            className={`rounded-full px-3 py-1 text-[12px] font-semibold transition ${
                              replyMode === 'larisa'
                                ? 'bg-[#FEF3C7] text-[#B45309]'
                                : 'bg-[#F3F1EE] text-muted hover:text-ink'
                            }`}
                          >
                            Răspunde lui Larisa
                          </button>
                        </div>

                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            value={replyDraft}
                            disabled={selectedTicket.status === 'waiting'}
                            onChange={(e) => setReplyDraft(e.target.value)}
                            placeholder={
                              replyMode === 'client'
                                ? 'Scrie un răspuns direct către client…'
                                : 'Trimite o instrucțiune pentru Larisa…'
                            }
                            className="flex-1 rounded-[10px] border border-line bg-warm/50 px-3.5 py-2.5 text-[13.5px] text-ink placeholder:text-muted/70 focus:border-ruby focus:bg-white focus:outline-none"
                          />
                          <button
                            type="submit"
                            disabled={!replyDraft.trim() || sendingReply || selectedTicket.status === 'waiting'}
                            className="inline-flex h-[42px] items-center gap-1.5 rounded-[10px] bg-ruby px-4 text-[13.5px] font-semibold text-white transition hover:bg-[#8D0D25] disabled:opacity-45"
                          >
                            <span>{replyMode === 'client' ? 'Trimite clientului' : 'Răspunde lui Larisa'}</span>
                            <ISend size={15} />
                          </button>
                        </div>
                      </form>
                    </div>
                  ) : (
                    <div className="flex h-[620px] items-center justify-center rounded-[16px] border border-line bg-white p-8 text-[14px] text-muted">
                      Selectează o conversație din listă.
                    </div>
                  )}

                  {/* Right Live Summary, AI Telemetry & Quick Action Panel */}
                  {selectedTicket && (() => {
                    const liveSummary = getTicketSummary(selectedTicket);
                    const riskBadge =
                      liveSummary.risk_level === 'high'
                        ? { text: 'Risc ridicat · Fraudă', cls: 'bg-[#FCE7EB] text-ruby' }
                        : liveSummary.risk_level === 'medium'
                          ? { text: 'Necesită operator', cls: 'bg-[#FEF3C7] text-[#B45309]' }
                          : { text: 'Automat · Live', cls: 'bg-[#EEF2FF] text-[#3730A3]' };
                    return (
                    <aside className="flex max-h-[620px] flex-col gap-3 overflow-y-auto rounded-[16px] border border-line bg-white p-5">
                      {/* Conversation summary: the situation, where it stands, the key points */}
                      <div className="rounded-[12px] border border-ruby/20 bg-[#FDF8F9] p-4">
                        <div className="text-[11px] font-bold uppercase tracking-[0.1em] text-ruby">
                          Rezumat conversație
                        </div>

                        <p className="mt-2 text-[14.5px] font-semibold leading-snug text-ink">
                          {liveSummary.headline}
                        </p>

                        <div className="mt-2.5 flex flex-wrap items-center gap-2">
                          <span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${riskBadge.cls}`}>
                            {riskBadge.text}
                          </span>
                          <span className="text-[12.5px] text-muted">{liveSummary.status_note}</span>
                        </div>

                        {liveSummary.key_points.length > 0 && (
                          <div className="mt-3.5 border-t border-line/70 pt-3">
                            <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-muted">
                              Puncte cheie
                            </div>
                            <ul className="mt-2 space-y-2 text-[13px] leading-snug text-ink">
                              {liveSummary.key_points.map((pt, idx) => {
                                const cut = pt.indexOf(': ');
                                const label = cut > 0 ? pt.slice(0, cut) : '';
                                const value = cut > 0 ? pt.slice(cut + 2) : pt;
                                return (
                                  <li key={idx} className="flex gap-2">
                                    <span className="mt-[1px] text-ruby">•</span>
                                    <span>
                                      {label && <span className="font-semibold">{label}: </span>}
                                      {value}
                                    </span>
                                  </li>
                                );
                              })}
                            </ul>
                          </div>
                        )}

                        <div className="mt-3.5 rounded-lg bg-white px-3 py-2.5 text-[12.5px] leading-snug text-ink ring-1 ring-line">
                          <span className="font-bold text-ruby">Recomandare: </span>
                          {liveSummary.recommended_action}
                        </div>
                      </div>

                      <div className="border-b border-line pb-2.5 pt-1">
                        <h3 className="f-head text-[15px] font-bold text-ink">Inspecție AI</h3>
                      </div>

                      <div className="rounded-[12px] border border-line bg-warm/50 p-3">
                        <div className="flex items-center justify-between text-[11px] font-bold uppercase tracking-[0.09em] text-muted">
                          <span>Intenție</span>
                          <span>Încredere</span>
                        </div>
                        <div className="mt-1.5 flex items-center justify-between gap-2">
                          <span className="truncate f-mono text-[12px] font-semibold text-ruby">
                            {selectedTicket.intent}
                          </span>
                          <span
                            className={`f-mono text-[14px] font-bold ${
                              selectedTicket.confidence < confidenceThreshold
                                ? 'text-[#C25E00]'
                                : 'text-ink'
                            }`}
                          >
                            {selectedTicket.confidence}%
                          </span>
                        </div>
                        <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-line">
                          <div
                            className={`h-full rounded-full ${
                              selectedTicket.confidence < confidenceThreshold
                                ? 'bg-[#D97706]'
                                : 'bg-ruby'
                            }`}
                            style={{ width: `${selectedTicket.confidence}%` }}
                          />
                        </div>
                      </div>
                    </aside>
                    );
                  })()}
                </div>
              </div>
            )}

            {/* ============================================================
                TAB 5: DEPARTAMENTE
               ============================================================ */}
            {activeTab === 'history' && <CustomerHistory />}

            {activeTab === 'departments' && (
              <div>
                <h1 className="f-head text-[28px] font-bold text-ink">Departamente</h1>
                <p className="mt-1 text-[14px] text-muted">
                  Distribuția rutării automate Larisa și starea cozilor pe departamente bancare.
                </p>

                <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {DEPARTMENTS.map((dept) => {
                    const count = tickets.filter((t) => t.department === dept.code).length;
                    const openCount = tickets.filter(
                      (t) => t.department === dept.code && t.status !== 'resolved',
                    ).length;

                    return (
                      <div
                        key={dept.code}
                        className="flex flex-col justify-between rounded-[16px] border border-line bg-white p-5 shadow-[0_8px_24px_-18px_rgba(11,11,13,0.1)]"
                      >
                        <div>
                          <div className="flex items-center justify-between">
                            <span className="rounded-full bg-[#FDF1F3] px-2.5 py-0.5 f-mono text-[11.5px] font-bold text-ruby">
                              {dept.code}
                            </span>
                            {/* Nothing measures an SLA yet, so it is shown in practice mode only */}
                            {OPERATOR_CONFIG.useMock && (
                              <span className="text-[12px] text-muted">SLA {dept.slaTarget}</span>
                            )}
                          </div>
                          <h2 className="f-head mt-3 text-[19px] font-bold text-ink">
                            {dept.name}
                          </h2>
                          <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">
                            {dept.description}
                          </p>
                        </div>

                        <div className="mt-5 border-t border-line pt-4">
                          <div className="flex items-center justify-between text-[12.5px]">
                            <span className="text-muted">
                              Active: <strong className="text-ink">{openCount}</strong> · Total:{' '}
                              <strong className="text-ink">{count}</strong>
                            </span>
                            <span className="f-mono font-semibold text-ruby">
                              {deptAutoPct(dept) ?? '—'}% AI
                            </span>
                          </div>
                          <button
                            type="button"
                            onClick={() => {
                              setDeptFilter(dept.code);
                              setQueueFilter('all');
                              setActiveTab('conversations');
                            }}
                            className="mt-3 w-full rounded-[10px] border border-line py-2 text-[13px] font-semibold text-ink transition hover:border-ruby hover:text-ruby"
                          >
                            Vezi conversațiile ({count})
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* ============================================================
                TAB 6: STATISTICI AI
               ============================================================ */}
            {activeTab === 'stats' && (
              <div>
                <h1 className="f-head text-[28px] font-bold text-ink">Statistici AI</h1>
                <p className="mt-1 text-[14px] text-muted">
                  Performanța pipeline-ului local Larisa (STT RO+RU → Normalizare → Decision Model).
                </p>

                <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div className="rounded-[16px] border border-line bg-white p-5">
                    <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-muted">
                      Rată automatizare
                    </div>
                    <div className="f-head mt-2 text-[34px] font-extrabold text-ink">{autoPct}%</div>
                    <div className="mt-1 text-[12.5px] text-muted">
                      {resolvedByLarisaTotal} cereri rezolvate fără intervenție umană
                    </div>
                  </div>
                  <div className="rounded-[16px] border border-line bg-white p-5">
                    <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-muted">
                      Latență medie locală
                    </div>
                    <div className="f-head mt-2 text-[34px] font-extrabold text-ink">
                      {avgLatencyMs} ms
                    </div>
                    <div className="mt-1 text-[12.5px] text-muted">
                      0 API-uri externe · executat on-premise
                    </div>
                  </div>
                  <div className="rounded-[16px] border border-line bg-white p-5">
                    <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-muted">
                      Mesaje sincronizate live
                    </div>
                    <div className="f-head mt-2 text-[34px] font-extrabold text-ruby">
                      {liveEventsCount}
                    </div>
                    <div className="mt-1 text-[12.5px] text-muted">
                      Primite din site-ul public în sesiunea curentă
                    </div>
                  </div>
                </div>

                <div className="mt-5 rounded-[18px] border border-line bg-white p-6">
                  <h2 className="f-head text-[18px] font-bold text-ink">
                    Volum &amp; automatizare pe departamente
                  </h2>
                  <div className="mt-5 space-y-4">
                    {DEPARTMENTS.map((dept) => {
                      const deptTickets = tickets.filter((t) => t.department === dept.code);
                      return (
                        <div key={dept.code}>
                          <div className="mb-1.5 flex items-center justify-between text-[13px]">
                            <span className="font-semibold text-ink">
                              {dept.code} · {dept.name}
                            </span>
                            <span className="f-mono text-[12px] text-muted">
                              {deptTickets.length} tichete · {deptAutoPct(dept) ?? '—'}% automat
                            </span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-[#F3F1EE]">
                            <div
                              className="h-full rounded-full bg-ruby"
                              style={{ width: `${deptAutoPct(dept) ?? 0}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {/* ============================================================
                TAB 7: SETĂRI
               ============================================================ */}
            {activeTab === 'settings' && (
              <div>
                <h1 className="f-head text-[28px] font-bold text-ink">Setări</h1>
                <p className="mt-1 text-[14px] text-muted">
                  Configurarea pragurilor de escaladare Larisa și preferințele operatorului.
                </p>

                <div className="mt-6 grid grid-cols-1 gap-5 lg:grid-cols-2">
                  <div className="rounded-[18px] border border-line bg-white p-6">
                    <h2 className="f-head text-[18px] font-bold text-ink">
                      Prag escaladare Larisa
                    </h2>
                    <p className="mt-1 text-[13.5px] text-muted">
                      Orice răspuns cu încredere sub pragul selectat intră automat în coada{' '}
                      <strong>Larisa întreabă</strong>.
                    </p>
                    <div className="mt-5">
                      <div className="flex items-center justify-between text-[13.5px]">
                        <span className="font-medium text-ink">Prag minim încredere</span>
                        <span className="f-mono text-[15px] font-bold text-ruby">
                          {confidenceThreshold}%
                        </span>
                      </div>
                      <input
                        type="range"
                        min={40}
                        max={85}
                        step={5}
                        value={confidenceThreshold}
                        onChange={(e) => setConfidenceThreshold(Number(e.target.value))}
                        className="mt-3 w-full accent-[#A6102B]"
                      />
                    </div>

                    <div className="mt-6 border-t border-line pt-4">
                      <label className="flex cursor-pointer items-center justify-between gap-3">
                        <div>
                          <div className="text-[14px] font-semibold text-ink">
                            Sincronizare live cu site-ul public
                          </div>
                          <div className="text-[12.5px] text-muted">
                            Primește instant mesajele din `/` prin BroadcastChannel
                          </div>
                        </div>
                        <input
                          type="checkbox"
                          checked={liveSyncEnabled}
                          onChange={(e) => setLiveSyncEnabled(e.target.checked)}
                          className="h-4 w-4 accent-[#A6102B]"
                        />
                      </label>
                    </div>
                  </div>

                  <div className="rounded-[18px] border border-line bg-white p-6">
                    <h2 className="f-head text-[18px] font-bold text-ink">
                      Rutare automată departamente
                    </h2>
                    <div className="mt-4 space-y-3">
                      {DEPARTMENTS.map((dept) => (
                        <label
                          key={dept.code}
                          className="flex cursor-pointer items-center justify-between rounded-[10px] border border-line px-3.5 py-2.5"
                        >
                          <span className="text-[13.5px] font-medium text-ink">
                            <span className="mr-2 f-mono text-[11.5px] font-bold text-ruby">
                              {dept.code}
                            </span>
                            {dept.name}
                          </span>
                          <input
                            type="checkbox"
                            checked={autoRoutingDepts[dept.code]}
                            onChange={(e) =>
                              setAutoRoutingDepts((prev) => ({
                                ...prev,
                                [dept.code]: e.target.checked,
                              }))
                            }
                            className="h-4 w-4 accent-[#A6102B]"
                          />
                        </label>
                      ))}
                    </div>

                    <div className="mt-5 border-t border-line pt-4 text-[12px] text-muted">
                      Mod API:{' '}
                      <span className="f-mono text-ink">
                        {backendConnected
                          ? `Conectat live (${OPERATOR_CONFIG.endpoint} + WS /ws/operator)`
                          : 'Fără conexiune (pornește backend-ul pe :8000)'}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
