import { useEffect, useState } from 'react';
import { FX_BASE, type FxRate } from '../services/larisaBackend';

export function RateStrip() {
  const [fx, setFx] = useState<FxRate[]>(FX_BASE);

  useEffect(() => {
    const t = window.setInterval(() => {
      setFx(
        FX_BASE.map((f) => {
          const d = (Math.random() - 0.5) * 0.04;
          return {
            ...f,
            buy: +(f.buy + d).toFixed(2),
            sell: +(f.sell + d).toFixed(2),
          };
        }),
      );
    }, 3500);
    return () => window.clearInterval(t);
  }, []);

  return (
    <div id="curs" className="rates" style={{ scrollMarginTop: 80 }} aria-label="Curs valutar">
      <div className="noscroll mx-auto flex max-w-6xl items-center gap-x-9 overflow-x-auto px-4 py-3.5">
        <span className="flex items-center gap-2 whitespace-nowrap text-[11.5px] font-bold uppercase tracking-[.14em] text-muted">
          <i className="live-dot" /> Curs valutar MDL
        </span>
        {fx.map((f) => (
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
        <span className="ml-auto hidden whitespace-nowrap text-xs text-muted lg:block">
          Valori demo
        </span>
      </div>
    </div>
  );
}
