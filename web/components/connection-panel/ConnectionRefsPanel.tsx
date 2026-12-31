"use client";

// K03 connection references and simulated tests (flag connection_tests). Shared by the Accounts page and the
// onboarding page (flag onboarding_connections). The actions check the flag and the API checks it again.
import { useState, type FormEvent } from "react";
import { retryConnectionAction, saveConnectionAction, testConnectionAction } from "@/app/accounts/actions";
import type { ConnectionRefOut } from "@/lib/api/connections";
import { Notice, useSubmit } from "@/components/FormState";
import { describeConnectionOutcome } from "@/components/connection-result/describe-outcome";

const KINDS = ["git", "aws", "workflow", "mcp"] as const;

export function ConnectionRefsPanel({ slug, initial }: { slug: string; initial: ConnectionRefOut[] }) {
  const [kind, setKind] = useState<(typeof KINDS)[number]>("git");
  const [label, setLabel] = useState("");
  const [reference, setReference] = useState("");
  const [rows, setRows] = useState(initial);
  const [status, setStatus] = useState<{ label: string; text: string } | null>(null);
  const { pending, message, success, run } = useSubmit();

  function onSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(
      async () => {
        const saved = await saveConnectionAction({ slug, kind, label, reference });
        if (!saved.ok) return saved;
        setRows((current) => [...current.filter((row) => !(row.kind === kind && row.label === label)), saved.data]);
        setLabel("");
        setReference("");
        return { ok: true };
      },
      "Connection reference saved.",
    );
  }

  return (
    <section aria-labelledby="connection-tests">
      <h2 id="connection-tests">Connection references and simulated tests</h2>
      <p className="hint">Only a reference name is stored. A simulated test never makes an outside call.</p>
      <form aria-label="Save connection reference" onSubmit={onSave} noValidate>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="cx-kind">Kind</label>
            <select id="cx-kind" value={kind} onChange={(e) => setKind(e.target.value as (typeof KINDS)[number])}>
              {KINDS.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="cx-label">Label</label>
            <input id="cx-label" value={label} onChange={(e) => setLabel(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="cx-ref">Reference name</label>
            <input id="cx-ref" value={reference} onChange={(e) => setReference(e.target.value)} />
          </div>
        </div>
        <p>
          <button className="btn primary" type="submit" disabled={pending}>
            {pending ? "Saving…" : "Save reference"}
          </button>
        </p>
        <Notice message={message} success={success} />
      </form>
      <ul>
        {rows.map((row) => (
          <li key={`${row.kind}:${row.label}`}>
            {row.kind} {row.label}: <code>{row.reference}</code>{" "}
            <span className="redacted" aria-label="Value redacted">
              (reference only, value redacted)
            </span>{" "}
            <button
              className="btn"
              type="button"
              onClick={() => {
                void testConnectionAction({ slug, kind: row.kind, label: row.label }).then((result) => {
                  setStatus({ label: row.label, text: describeConnectionOutcome(result) });
                });
              }}
            >
              Test
            </button>{" "}
            <button
              className="btn"
              type="button"
              onClick={() => {
                void retryConnectionAction({ slug, kind: row.kind, label: row.label }).then((result) => {
                  setStatus({ label: row.label, text: describeConnectionOutcome(result) });
                });
              }}
            >
              Retry
            </button>
          </li>
        ))}
      </ul>
      {status && (
        <p role="status">
          Last simulated result for {status.label}: {status.text}
        </p>
      )}
    </section>
  );
}
