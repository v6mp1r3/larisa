import { IMic, Mark } from './Icons';
import type { CustomerAccount } from '../services/larisaBackend';

interface HeaderProps {
  go: (id: string) => void;
  openLarisa: () => void;
  customer: CustomerAccount | null;
  onAuth: () => void;
  onAccount: () => void;
  onLogout: () => void;
}

const NAV_ITEMS: ReadonlyArray<[string, string]> = [
  ['Credite', 'credite'],
  ['Carduri', 'carduri'],
  ['Depozite', 'depozite'],
  ['Curs valutar', 'curs'],
];

export function Header({ go, openLarisa, customer, onAuth, onAccount, onLogout }: HeaderProps) {
  return (
    <header className="hdr sticky top-0 z-50">
      <div className="mx-auto flex h-[68px] max-w-6xl items-center justify-between gap-4 px-4">
        <button
          type="button"
          className="flex items-center gap-3"
          onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
          aria-label="Nistru Banca, la început"
        >
          <Mark size={34} />
          <span className="f-head text-[22px] font-bold leading-none">Nistru Banca</span>
        </button>
        <nav className="hidden items-center gap-1 md:flex" aria-label="Navigare principală">
          {NAV_ITEMS.map(([label, id]) => (
            <button key={id} type="button" className="navbtn" onClick={() => go(id)}>
              {label}
            </button>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          {customer ? (
            <>
              <button type="button" className="navbtn font-bold" onClick={onAccount}>
                Contul meu
              </button>
              <span className="hidden text-sm font-semibold lg:inline">{customer.name}</span>
              <button type="button" className="navbtn" onClick={onLogout}>
                Ieșire
              </button>
            </>
          ) : (
            <button type="button" className="navbtn font-bold" onClick={onAuth}>
              Autentificare
            </button>
          )}
          <button type="button" className="btn btn-dark !px-5 !py-2.5" onClick={openLarisa}>
            <IMic size={17} /> <span className="hidden sm:inline">Vorbește cu Larisa</span>
            <span className="sm:hidden">Larisa</span>
          </button>
        </div>
      </div>
    </header>
  );
}
