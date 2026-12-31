"use client";

// K05 disconnect list on the onboarding connect step. A reference is removed only after a second click on its
// confirm button, so one stray click cannot drop it. The server action calls the API, which checks the role and the
// flag on every call.
import { useRouter } from "next/navigation";
import { useState } from "react";
import { disconnectConnectionAction } from "@/app/onboarding/actions";
import type { ConnectionRefOut } from "@/lib/api/connections";

type RowKey = string;

export function OnboardingDisconnect({ slug, refs }: { slug: string; refs: ConnectionRefOut[] }) {
  const router = useRouter();
  const [confirming, setConfirming] = useState<RowKey | null>(null);
  const [pending, setPending] = useState<RowKey | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function disconnect(ref: ConnectionRefOut) {
    const key = `${ref.kind}/${ref.label}`;
    if (pending) return;
    setPending(key);
    setMessage(null);
    try {
      const result = await disconnectConnectionAction({ slug, kind: ref.kind, label: ref.label });
      setMessage(result.message);
      if (result.ok) router.refresh();
    } catch {
      setMessage("The reference could not be removed. Try again in a moment.");
    } finally {
      setConfirming(null);
      setPending(null);
    }
  }

  if (refs.length === 0) {
    return <p className="hint">No connection references are saved for this project.</p>;
  }

  return (
    <div>
      <table>
        <caption className="hint">Saved connection references. Only the reference name is shown, never a value.</caption>
        <thead>
          <tr>
            <th>Kind</th>
            <th>Label</th>
            <th>Reference</th>
            <th>
              <span className="hint">Action</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {refs.map((ref) => {
            const key = `${ref.kind}/${ref.label}`;
            const isConfirming = confirming === key;
            const isPending = pending === key;
            return (
              <tr key={key}>
                <td>{ref.kind}</td>
                <td>{ref.label}</td>
                <td>{ref.reference}</td>
                <td>
                  <button
                    className="btn"
                    type="button"
                    aria-disabled={pending !== null}
                    onClick={() => (isConfirming ? void disconnect(ref) : setConfirming(key))}
                  >
                    {isPending ? "Removing…" : isConfirming ? `Confirm disconnect ${ref.label}` : `Disconnect ${ref.label}`}
                  </button>
                  {isConfirming && !isPending && (
                    <button className="btn" type="button" onClick={() => setConfirming(null)}>
                      Keep {ref.label}
                    </button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {message && (
        <p role="status" className="hint">
          {message}
        </p>
      )}
    </div>
  );
}
