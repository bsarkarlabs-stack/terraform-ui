"use client";

// The "choose a target" form with the content that was loaded for the shown choice. While the selection differs from
// what is shown, the content is hidden, so a request cannot go to a target other than the selected one (F2). The
// content stays mounted: going back to the shown value brings the typed values back.
import { useState, type ReactNode } from "react";

export type Choice = {
  name: string;
  id: string;
  label: string;
  value: string;
  options: { value: string; label: string }[];
};

type Props = {
  action: string;
  formLabel: string;
  submitLabel: string;
  hidden: Record<string, string>;
  choices: Choice[];
  children: ReactNode;
  // Tests set a selection that differs from the shown one; the page never passes it.
  initialSelection?: Record<string, string>;
};

export function ChoiceGate({ action, formLabel, submitLabel, hidden, choices, children, initialSelection }: Props) {
  const [selected, setSelected] = useState<Record<string, string>>(initialSelection ?? {});
  const stale = choices.some((c) => (selected[c.name] ?? c.value) !== c.value);

  return (
    <>
      <form method="get" action={action} aria-label={formLabel} className="panel" style={{ marginBottom: 16 }}>
        {Object.entries(hidden).map(([name, value]) => (
          <input key={name} type="hidden" name={name} value={value} />
        ))}
        <div className="grid-2">
          {choices.map((c) => (
            <div className="field" key={c.name}>
              <label htmlFor={c.id}>{c.label}</label>
              <select
                id={c.id}
                name={c.name}
                value={selected[c.name] ?? c.value}
                onChange={(e) => setSelected((now) => ({ ...now, [c.name]: e.target.value }))}
              >
                {c.options.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </div>
        <p>
          <button className="btn secondary" type="submit">
            {submitLabel}
          </button>
        </p>
        <p role="status" className={stale ? "notice warn" : undefined}>
          {stale ? `Your selection changed. Press "${submitLabel}" to load it.` : ""}
        </p>
      </form>
      <div hidden={stale}>{children}</div>
    </>
  );
}
