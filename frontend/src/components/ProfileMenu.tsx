import { useEffect, useRef, useState } from 'react';
import type { CustomerAccount } from '../services/larisaBackend';

interface ProfileMenuProps {
  customer: CustomerAccount;
  onProfile: () => void;
  onAccount: () => void;
  onLogout: () => void;
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? '') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase() || '?';
}

/** Round profile picture in the header. Opens a small menu: Contul meu, then Ieșire. */
export function ProfileMenu({ customer, onProfile, onAccount, onLogout }: ProfileMenuProps) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const item = 'block w-full rounded-lg px-3 py-2 text-left text-[14.5px] font-semibold hover:bg-warm';

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        className="grid h-10 w-10 place-items-center rounded-full bg-ruby text-[14px] font-bold text-white ring-2 ring-white transition hover:bg-ruby-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ruby"
        aria-label={`Profil: ${customer.name}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {initials(customer.name)}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-12 z-[60] w-52 rounded-xl border border-line bg-white p-1.5 shadow-xl">
          <div className="border-b border-line px-3 pb-2 pt-1.5">
            <div className="truncate text-sm font-bold">{customer.name}</div>
            <div className="truncate text-xs text-muted">{customer.email}</div>
          </div>
          <button type="button" role="menuitem" className={`${item} mt-1.5`} onClick={() => { setOpen(false); onProfile(); }}>
            Datele mele
          </button>
          <button type="button" role="menuitem" className={item} onClick={() => { setOpen(false); onAccount(); }}>
            Contul meu
          </button>
          <button type="button" role="menuitem" className={item} onClick={() => { setOpen(false); onLogout(); }}>
            Ieșire
          </button>
        </div>
      )}
    </div>
  );
}
