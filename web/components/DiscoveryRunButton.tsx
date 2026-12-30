"use client";

// The "Run discovery" button of the inventory page (D.10-2), also used to refresh a target that has data (D04). It calls a server action and shows the result.
// One Idempotency-Key is kept for an attempt that failed without an answer, so a retry cannot start a second run.
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { startDiscoveryRunAction } from "@/lib/actions/discovery";
import { newIdempotencyKey } from "./idempotency-key";

const UNAVAILABLE = "The discovery run could not be started. Try again in a moment.";

export function DiscoveryRunButton({
  slug,
  targetKey,
  label,
  disabled,
  action = "Run discovery",
}: {
  slug: string;
  targetKey: string;
  label: string;
  disabled: boolean;
  action?: string;
}) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const attemptKey = useRef<string | null>(null);

  async function run() {
    if (pending || disabled) return;
    setPending(true);
    setMessage(null);
    attemptKey.current ??= newIdempotencyKey();
    try {
      const result = await startDiscoveryRunAction({ slug, targetKey, idempotencyKey: attemptKey.current });
      if (!result.ok && result.retryable) {
        setMessage(result.message);
        return;
      }
      attemptKey.current = null;
      setMessage(result.message);
      if (result.ok) router.refresh();
    } catch {
      // No answer is known, so the key is kept: a retry with it cannot start a second run.
      setMessage(UNAVAILABLE);
    } finally {
      setPending(false);
    }
  }

  return (
    <div style={{ marginTop: 8 }}>
      <button className="btn secondary" type="button" onClick={run} disabled={pending || disabled}>
        {pending ? "Starting discovery…" : `${action} for ${label}`}
      </button>
      {disabled && <span className="hint"> A run is already in progress for this target.</span>}
      {message && (
        <p role="status" className="hint" style={{ margin: "8px 0 0" }}>
          {message}
        </p>
      )}
    </div>
  );
}
