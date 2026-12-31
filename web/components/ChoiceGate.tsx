"use client";

// The "choose a target" form with the content that was loaded for the shown choice. While the selection differs from
// what is shown, the content is hidden, so a request cannot go to a target other than the selected one (F2). The
// content stays mounted: going back to the shown value brings the typed values back. When "Show form" changes the
// shown choice, the page it loads moves keyboard focus to the first field of the form (A03).
import { useEffect, useRef, useState, type ReactNode } from "react";

const FOCUS_REQUEST_KEY = "sbe-choice-gate-focus";
const FOCUS_REQUEST_MS = 15_000;
const FIELD_SELECTOR = "input:not([type='hidden']):not([disabled]), select:not([disabled]), textarea:not([disabled])";

// A submit that changed the shown choice leaves a short-lived request for the page it loads (a full GET navigation).
export function requestFocusAfterShow(label: string, now: number = Date.now()): void {
  try {
    window.sessionStorage.setItem(FOCUS_REQUEST_KEY, JSON.stringify({ label, at: now }));
  } catch {
    // Storage is blocked: focus stays where the browser leaves it, and the form still works.
  }
}

// Returns true once for the form labelled `label` when a fresh request was left by its submit, and clears it.
export function takeFocusRequest(label: string, now: number = Date.now()): boolean {
  if (typeof window === "undefined") return false;
  try {
    const raw = window.sessionStorage.getItem(FOCUS_REQUEST_KEY);
    if (raw === null) return false;
    window.sessionStorage.removeItem(FOCUS_REQUEST_KEY);
    const request = JSON.parse(raw) as { label?: unknown; at?: unknown };
    return request.label === label && typeof request.at === "number" && now - request.at <= FOCUS_REQUEST_MS;
  } catch {
    return false;
  }
}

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
  const contentRef = useRef<HTMLDivElement>(null);

  // The page loaded by a changed choice starts with the first field focused, not with the page body (A03).
  useEffect(() => {
    if (takeFocusRequest(formLabel)) contentRef.current?.querySelector<HTMLElement>(FIELD_SELECTOR)?.focus();
  }, [formLabel]);

  return (
    <>
      <form
        method="get"
        action={action}
        aria-label={formLabel}
        className="panel"
        style={{ marginBottom: 16 }}
        onSubmit={() => {
          if (stale) requestFocusAfterShow(formLabel);
        }}
      >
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
      <div ref={contentRef} hidden={stale}>
        {children}
      </div>
    </>
  );
}
