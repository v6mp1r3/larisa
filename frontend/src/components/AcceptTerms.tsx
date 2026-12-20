interface AcceptTermsProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  onView?: () => void;
}

export function AcceptTerms({ checked, onChange, label, onView }: AcceptTermsProps) {
  return (
    <label className="flex cursor-pointer items-start gap-2 text-sm">
      <input type="checkbox" className="mt-1 accent-[#a6102b]" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>
        {label}
        {onView && (
          <>
            {' '}
            <button type="button" className="font-semibold underline" onClick={(e) => { e.preventDefault(); onView(); }}>
              Vezi contractul
            </button>
          </>
        )}
      </span>
    </label>
  );
}
