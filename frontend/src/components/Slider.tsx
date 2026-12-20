interface SliderProps {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (value: number) => void;
  /** Text under the track, for the two ends of the range. */
  ends?: [string, string];
}

export function Slider({ label, value, min, max, step, onChange, ends }: SliderProps) {
  const fill = ((value - min) / (max - min)) * 100;
  return (
    <label className="block text-sm font-semibold">
      {label}
      <input
        type="range"
        className="slider"
        min={min}
        max={max}
        step={step}
        value={value}
        style={{ ['--fill' as string]: `${fill}%` }}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      {ends && (
        <span className="mt-0.5 flex justify-between text-[11px] font-normal text-muted">
          <span>{ends[0]}</span>
          <span>{ends[1]}</span>
        </span>
      )}
    </label>
  );
}
