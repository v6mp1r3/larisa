import { DEMO_PHRASES } from '../services/larisaBackend';
import { IMic } from './Icons';
import { RibbonArt } from './RibbonArt';

interface HeroProps {
  openLarisa: () => void;
  go: (id: string) => void;
  tryPhrase: (phrase: string) => void;
}

export function Hero({ openLarisa, go, tryPhrase }: HeroProps) {
  return (
    <section className="hero">
      <div className="art-mask absolute bottom-0 right-0 top-0 hidden w-[66%] md:block">
        <RibbonArt />
      </div>
      <div className="relative mx-auto max-w-6xl px-4 pb-6 pt-10 md:pb-11 md:pt-12">
        <div className="max-w-[560px]">
          <h1 className="f-head text-[42px] font-extrabold leading-[1.02] sm:text-[58px]">
            Banca ta,
            <br />
            acasă în Moldova.
          </h1>
          <p className="mt-5 max-w-md text-[17px] leading-relaxed text-white/75">
            Vorbește sau scrie cum îți e obiceiul. Larisa, asistentul nostru AI local, te înțelege.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <button type="button" className="btn btn-ruby" onClick={openLarisa}>
              <IMic size={18} /> Vorbește cu Larisa
            </button>
            <button type="button" className="btn btn-line" onClick={() => go('produse')}>
              Produse
            </button>
          </div>
          <button
            type="button"
            onClick={() => tryPhrase(DEMO_PHRASES[2])}
            className="mt-6 block text-left text-[13.5px] text-white/60 transition hover:text-white"
          >
            Încearcă:{' '}
            <span className="underline decoration-ruby decoration-2 underline-offset-4">
              „{DEMO_PHRASES[2]}”
            </span>
          </button>
        </div>
        <div className="mt-8 h-[250px] md:hidden">
          <RibbonArt />
        </div>
      </div>
    </section>
  );
}
