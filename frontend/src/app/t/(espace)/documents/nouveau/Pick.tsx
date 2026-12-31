export type Option<T extends string> = { value: T; label: string; hint: React.ReactNode; off?: string };

/** One setting on one line: its name, the choices side by side, and what the chosen one means. */
export function Pick<T extends string>({ title, name, value, options, onChange, note }:
  { title: string; name: string; value: T; options: Option<T>[]; onChange: (v: T) => void; note?: React.ReactNode }) {
  const chosen = options.find((o) => o.value === value);
  const off = options.filter((o) => o.off);
  return (
    <fieldset className="set">
      <legend>{title}</legend>
      <div className="choices">
        {options.map((o) => (
          <label key={o.value} className="choice" title={o.off}>
            <input type="radio" className="sr" name={name} checked={value === o.value} disabled={Boolean(o.off)} onChange={() => onChange(o.value)} />
            {o.label}
          </label>
        ))}
      </div>
      <p className="hint" aria-live="polite">{chosen?.hint}{off.length > 0 && <> {off.map((o) => o.label).join(" et ")} : {off[0].off}.</>}</p>
      {note && <p className="hint">{note}</p>}
    </fieldset>
  );
}
