import type { ReactNode } from 'react';

interface IconProps {
  size?: number;
  sw?: number;
  fill?: string;
}

interface IcInternalProps extends IconProps {
  d: ReactNode;
}

function Ic({ d, size = 20, sw = 2, fill = 'none' }: IcInternalProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={fill}
      stroke="currentColor"
      strokeWidth={sw}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {d}
    </svg>
  );
}

export function IMic(props: IconProps) {
  return (
    <Ic
      {...props}
      d={
        <>
          <rect x="9" y="3" width="6" height="12" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
        </>
      }
    />
  );
}

export function IStop(props: IconProps) {
  return <Ic {...props} fill="currentColor" d={<rect x="6" y="6" width="12" height="12" rx="2" />} />;
}

export function ISend(props: IconProps) {
  return <Ic {...props} d={<path d="M5 12h14M13 6l6 6-6 6" />} />;
}

export function IClose(props: IconProps) {
  return <Ic {...props} d={<path d="M6 6l12 12M18 6L6 18" />} />;
}

export function IArrow(props: IconProps) {
  return <Ic {...props} d={<path d="M5 12h14M13 6l6 6-6 6" />} />;
}

export function ILock(props: IconProps) {
  return (
    <Ic
      {...props}
      d={
        <>
          <rect x="5" y="11" width="14" height="9" rx="2" />
          <path d="M8 11V8a4 4 0 0 1 8 0v3" />
        </>
      }
    />
  );
}

interface MarkProps {
  size?: number;
  fg?: string;
  dark?: string;
}

/* Semnul băncii: o „rujă” simplă (două pătrate rotite) */
export function Mark({ size = 32, fg = '#A6102B', dark = '#0B0B0D' }: MarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect x="9" y="9" width="14" height="14" fill={fg} />
      <rect x="9" y="9" width="14" height="14" fill={fg} transform="rotate(45 16 16)" />
      <rect x="13" y="13" width="6" height="6" fill={dark} transform="rotate(45 16 16)" />
      <rect x="14.8" y="14.8" width="2.4" height="2.4" fill="#fff" transform="rotate(45 16 16)" />
    </svg>
  );
}

export function LarisaAvatar({ size = 36 }: { size?: number }) {
  return (
    <div className="larisa-av" style={{ width: size, height: size }}>
      <Mark size={size * 0.62} fg="#fff" dark="#A6102B" />
    </div>
  );
}
