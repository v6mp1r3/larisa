import { useId, useMemo } from 'react';
import { Mark } from './Icons';

const P: ReadonlyArray<[number, number]> = [
  [-60, 410],
  [230, 520],
  [440, 60],
  [860, 120],
];

const bez = (t: number): [number, number] => {
  const u = 1 - t;
  const x =
    u * u * u * P[0][0] +
    3 * u * u * t * P[1][0] +
    3 * u * t * t * P[2][0] +
    t * t * t * P[3][0];
  const y =
    u * u * u * P[0][1] +
    3 * u * u * t * P[1][1] +
    3 * u * t * t * P[2][1] +
    t * t * t * P[3][1];
  return [x, y];
};

const tang = (t: number): [number, number] => {
  const u = 1 - t;
  const dx =
    3 * u * u * (P[1][0] - P[0][0]) +
    6 * u * t * (P[2][0] - P[1][0]) +
    3 * t * t * (P[3][0] - P[2][0]);
  const dy =
    3 * u * u * (P[1][1] - P[0][1]) +
    6 * u * t * (P[2][1] - P[1][1]) +
    3 * t * t * (P[3][1] - P[2][1]);
  const l = Math.hypot(dx, dy);
  return [dx / l, dy / l];
};

interface MotifProps {
  x: number;
  y: number;
  rot: number;
  s?: number;
}

function Motif({ x, y, rot, s = 1 }: MotifProps) {
  const corners: ReadonlyArray<[number, number]> = [
    [27, 0],
    [-27, 0],
    [0, 27],
    [0, -27],
  ];
  return (
    <g transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${rot.toFixed(1)}) scale(${s})`}>
      <path d="M0 -21 L21 0 L0 21 L-21 0Z" fill="none" stroke="#F3E9DC" strokeWidth="2.2" />
      <path d="M0 -12 L12 0 L0 12 L-12 0Z" fill="#F3E9DC" />
      <path d="M0 -5 L5 0 L0 5 L-5 0Z" fill="#7A0B20" />
      {corners.map(([a, b], i) => (
        <rect
          key={i}
          x={a - 2.5}
          y={b - 2.5}
          width="5"
          height="5"
          fill="#F3E9DC"
          transform={`rotate(45 ${a} ${b})`}
        />
      ))}
    </g>
  );
}

interface CurvePoint {
  t: number;
  x: number;
  y: number;
  tx: number;
  ty: number;
  nx: number;
  ny: number;
  len: number;
}

export function RibbonArt() {
  const uid = useId().replace(/:/g, '');

  const art = useMemo(() => {
    const N = 220;
    const H = 60;
    const pts: CurvePoint[] = [];

    for (let i = 0; i <= N; i++) {
      const t = i / N;
      const [x, y] = bez(t);
      const [tx, ty] = tang(t);
      pts.push({ t, x, y, tx, ty, nx: -ty, ny: tx, len: 0 });
    }

    let len = 0;
    for (let i = 1; i < pts.length; i++) {
      len += Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y);
      pts[i].len = len;
    }

    const edge = (o: number): Array<[number, number]> =>
      pts.map((p) => [p.x + p.nx * o, p.y + p.ny * o]);

    const L = edge(H);
    const R = edge(-H).reverse();
    const shape =
      'M' + [...L, ...R].map((q) => `${q[0].toFixed(1)} ${q[1].toFixed(1)}`).join('L') + 'Z';

    const every = (step: number, off: number): CurvePoint[] => {
      const out: CurvePoint[] = [];
      let next = off;
      pts.forEach((p) => {
        if (p.len >= next) {
          out.push(p);
          next += step;
        }
      });
      return out;
    };

    const motifs = every(62, 20).map((p) => ({
      x: p.x,
      y: p.y,
      rot: (Math.atan2(p.ty, p.tx) * 180) / Math.PI,
    }));

    const dots: Array<[number, number]> = [];
    every(11, 0).forEach((p) => {
      [H - 8, -(H - 8)].forEach((o) => dots.push([p.x + p.nx * o, p.y + p.ny * o]));
    });

    const sq: Array<{ x: number; y: number; rot: number }> = [];
    every(22, 6).forEach((p) => {
      [H - 19, -(H - 19)].forEach((o) =>
        sq.push({
          x: p.x + p.nx * o,
          y: p.y + p.ny * o,
          rot: (Math.atan2(p.ty, p.tx) * 180) / Math.PI + 45,
        }),
      );
    });

    return { shape, motifs, dots, sq };
  }, []);

  return (
    <svg
      viewBox="0 0 800 480"
      preserveAspectRatio="xMaxYMid slice"
      className="h-full w-full"
      role="img"
      aria-label="Panglică brodată cu motive tradiționale și card Nistru Banca"
    >
      <defs>
        <linearGradient id={`rb${uid}`} x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#6B0A1C" />
          <stop offset=".45" stopColor="#C4162F" />
          <stop offset=".7" stopColor="#A6102B" />
          <stop offset="1" stopColor="#7A0B20" />
        </linearGradient>
        <linearGradient id={`cd${uid}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#202024" />
          <stop offset="1" stopColor="#0A0A0C" />
        </linearGradient>
        <filter id={`sh${uid}`} x="-20%" y="-20%" width="140%" height="150%">
          <feDropShadow dx="0" dy="22" stdDeviation="16" floodColor="#000" floodOpacity=".6" />
        </filter>
      </defs>
      <path d={art.shape} fill={`url(#rb${uid})`} />
      {art.dots.map((d, i) => (
        <circle key={i} cx={d[0]} cy={d[1]} r="1.7" fill="#F3E9DC" opacity=".9" />
      ))}
      {art.sq.map((q, i) => (
        <rect
          key={i}
          x={q.x - 2.4}
          y={q.y - 2.4}
          width="4.8"
          height="4.8"
          fill="#F3E9DC"
          opacity=".75"
          transform={`rotate(${q.rot.toFixed(1)} ${q.x.toFixed(1)} ${q.y.toFixed(1)})`}
        />
      ))}
      {art.motifs.map((m, i) => (
        <Motif key={i} {...m} />
      ))}
      <g transform="translate(500 250) rotate(-13)" filter={`url(#sh${uid})`}>
        <rect
          x="-150"
          y="-95"
          width="300"
          height="190"
          rx="16"
          fill={`url(#cd${uid})`}
          stroke="rgba(255,255,255,.12)"
        />
        <g transform="translate(-122 -66)">
          <Mark size={26} />
        </g>
        <text
          x="-88"
          y="-48"
          fill="#fff"
          fontFamily="Bricolage Grotesque, sans-serif"
          fontWeight="700"
          fontSize="17"
          letterSpacing="-0.3"
        >
          Nistru Banca
        </text>
        <rect x="-122" y="-8" width="44" height="34" rx="6" fill="#D9D4CC" />
        <path d="M-122 9h44M-100 -8v34" stroke="#9A948A" strokeWidth="1.2" />
        <g stroke="#fff" strokeWidth="2" fill="none" strokeLinecap="round" opacity=".8">
          <path d="M-62 4q6 5 0 10" />
          <path d="M-54 0q10 9 0 18" />
          <path d="M-46 -4q14 13 0 26" />
        </g>
        <g transform="translate(78 8) scale(2.4)">
          <Motif x={0} y={0} rot={0} s={1} />
        </g>
        <g transform="translate(78 8) scale(1.2)" opacity=".0" />
      </g>
    </svg>
  );
}
