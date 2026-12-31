"use client";

// Retry button for one failed simulated run (G04). One Idempotency-Key is kept for an attempt that got no answer, so a
// retry of the same click cannot start a second run.
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { retryRunAction } from "@/app/requests/[id]/runs/[runId]/actions";
import { newIdempotencyKey } from "./idempotency-key";
import { RETRY_UNAVAILABLE } from "@/lib/plan-review";

export function RunRetry({ slug, code, runId }: { slug: string; code: string; runId: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const attemptKey = useRef<string | null>(null);

  async function retry() {
    if (pending) return;
    setPending(true);
    setMessage(null);
    attemptKey.current ??= newIdempotencyKey();
    try {
      const result = await retryRunAction({ slug, code, runId, idempotencyKey: attemptKey.current });
      setMessage(result.message);
      if (result.ok) {
        attemptKey.current = null;
        router.refresh();
      }
    } catch {
      setMessage(RETRY_UNAVAILABLE);
    } finally {
      setPending(false);
    }
  }

  return (
    <div>
      <button className="btn" type="button" onClick={retry} aria-disabled={pending}>
        {pending ? "Starting retry…" : "Retry this run"}
      </button>
      {message && (
        <p role="status" className="hint">
          {message}
        </p>
      )}
    </div>
  );
}
