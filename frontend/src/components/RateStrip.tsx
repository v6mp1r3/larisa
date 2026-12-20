import { FX_BASE } from '../services/larisaBackend';

/** Fixed example rates of a fictional bank. They must not move: that would look like a live feed. */
export function RateStrip({ onExchange }: { onExchange: () => void }) {
  return (
    <div id="curs" className="rates" style={{ scrollMarginTop: 80 }} aria-label="Curs valutar">
      <div className="noscroll mx-auto flex max-w-6xl items-center gap-x-9 overflow-x-auto px-4 py-3.5">
        <span className="whitespace-nowrap text-[11.5px] font-bold uppercase tracking-[.14em] text-muted">
          Curs valutar MDL · valori demo
        </span>
        {FX_BASE.map((f) => (
          <span key={f.code} className="flex items-baseline gap-3 whitespace-nowrap">
            <b className="f-head text-[16px] font-bold">{f.code}</b>
            <span className="f-mono text-[13px]">
              <span className="text-muted">cump.</span> {f.buy.toFixed(2)}
            </span>
            <span className="f-mono text-[13px]">
              <span className="text-muted">vânz.</span> {f.sell.toFixed(2)}
            </span>
          </span>
        ))}
        <button type="button" className="ml-auto whitespace-nowrap text-[14px] font-bold text-ruby" onClick={onExchange}>
          Schimbă valută
        </button>
      </div>
    </div>
  );
}
