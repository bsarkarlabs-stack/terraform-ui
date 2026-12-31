"use client";

// The review step before a request is created (A02). Focus moves to its heading so keyboard and screen reader users
// land on it. Editing any value closes it (the forms compare the reviewed values).
import { useEffect, useRef } from "react";
import type { ReviewRow } from "@/lib/change-review";

export function ReviewSummary({
  rows,
  pending,
  onSubmit,
  onBack,
}: {
  rows: ReviewRow[];
  pending: boolean;
  onSubmit: () => void;
  onBack: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  return (
    <section aria-labelledby="review-heading" className="panel">
      <h2 id="review-heading" tabIndex={-1} ref={heading}>
        Review the request
      </h2>
      <dl>
        {rows.map((row) => (
          <div key={row.key ?? row.label}>
            <dt>
              <strong>{row.label}</strong>
            </dt>
            <dd>{row.value}</dd>
          </div>
        ))}
      </dl>
      <p>
        <button type="button" className="btn primary" disabled={pending} aria-busy={pending || undefined} onClick={onSubmit}>
          {pending ? "Sending…" : "Submit request"}
        </button>{" "}
        <button type="button" className="btn secondary" disabled={pending} onClick={onBack}>
          Back to the form
        </button>
      </p>
    </section>
  );
}
