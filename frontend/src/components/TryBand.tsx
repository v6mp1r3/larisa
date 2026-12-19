import { DEMO_PHRASES } from '../services/larisaBackend';
import { IMic } from './Icons';

interface TryBandProps {
  tryPhrase: (phrase: string) => void;
}

export function TryBand({ tryPhrase }: TryBandProps) {
  return (
    <section className="mx-auto max-w-6xl px-4 pb-16 pt-6">
      <div className="tryband p-7 sm:p-10">
        <div className="relative z-[1] max-w-xl">
          <div className="mb-2 text-[11.5px] font-bold uppercase tracking-[.16em] text-white/60">
            Larisa · AI local
          </div>
          <h2 className="f-head text-[28px] font-bold leading-tight sm:text-[34px]">
            Vorbești cum vorbești. Larisa înțelege.
          </h2>
          <p className="mt-3 text-[15px] leading-relaxed text-white/70">
            Română cu regionalisme și cuvinte rusești, fără meniuri și fără să alegi limba. Alege o
            frază sau spune-o cu vocea ta.
          </p>
        </div>
        <div className="relative z-[1] mt-6 flex flex-wrap gap-2.5">
          {DEMO_PHRASES.map((p) => (
            <button key={p} type="button" className="tchip" onClick={() => tryPhrase(p)}>
              <IMic size={15} /> {p}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
