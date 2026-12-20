import { PRODUCTS } from '../data/products';
import { IArrow, Mark } from './Icons';

interface ProductsProps {
  flash: string | null;
  ask: (question: string) => void;
  openService: (tab: 'card_open' | 'credit_open' | 'deposit_open' | 'payment' | 'bill' | 'exchange') => void;
}

export function Products({ flash, ask, openService }: ProductsProps) {
  return (
    <section
      id="produse"
      className="mx-auto max-w-6xl px-4 pb-6 pt-7"
      style={{ scrollMarginTop: 80 }}
      aria-label="Produse bancare"
    >
      <div className="ie-strip mb-6" aria-hidden="true" />
      <div className="mb-5">
        <div className="tag mb-2">Produse</div>
        <h2 className="f-head text-[30px] font-bold sm:text-[38px]">
          Tot ce ai nevoie, într-un singur loc.
        </h2>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {PRODUCTS.map((p) => (
          <article id={p.id} key={p.id} className={`pcard ${flash === p.id ? 'glow' : ''}`}>
            <div className="absolute right-5 top-5 opacity-90">
              <Mark size={20} />
            </div>
            <span className="tag">{p.tag}</span>
            <h3 className="f-head mt-2 text-[20px] font-bold">{p.title}</h3>
            <div className="big mt-4">{p.big}</div>
            <div className="mb-4 mt-2 text-[12px] font-bold uppercase tracking-wider text-muted">
              {p.unit}
            </div>
            <p className="mb-6 text-[14.5px] leading-relaxed text-muted">{p.text}</p>
            {p.action && (
              <button
                type="button"
                onClick={() => openService(p.action!.tab)}
                className="btn btn-ruby mt-auto !py-2.5 !text-[14px]"
              >
                {p.action.label}
              </button>
            )}
            {p.secondary && (
              <button type="button" onClick={() => openService(p.secondary!.tab)} className="mt-3 flex items-center gap-2 text-[14.5px] font-bold text-ruby">
                {p.secondary.label} <IArrow size={16} />
              </button>
            )}
            <button
              type="button"
              onClick={() => ask(p.ask)}
              className={`${p.action ? 'mt-3' : 'mt-auto'} flex items-center gap-2 text-[14.5px] font-bold text-ruby`}
            >
              Întreabă Larisa <IArrow size={16} />
            </button>
          </article>
        ))}
      </div>
      <p className="mt-4 text-xs text-muted">Bancă fictivă, doar pentru demo.</p>
    </section>
  );
}
