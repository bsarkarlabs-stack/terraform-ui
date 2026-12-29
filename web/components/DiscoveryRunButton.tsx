"use client";

// The "Run discovery" button in the inventory pending panel (D.10-2). It calls a server action and shows the result.
// One Idempotency-Key is kept for an attempt that failed without an answer, so a retry cannot start a second run.
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { startDiscoveryRunAction } from "@/lib/actions/discovery";

export function DiscoveryRunButton({
  slug,
  targetKey,
  label,
  disabled,
}: {
  slug: string;
  targetKey: string;
  label: string;
  disabled: boolean;
}) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const attemptKey = useRef<string | null>(null);

  async function run() {
    if (pending || disabled) return;
    setPending(true);
    setMessage(null);
    attemptKey.current ??= crypto.randomUUID();
    const result = await startDiscoveryRunAction({ slug, targetKey, idempotencyKey: attemptKey.current });
    setPending(false);
    if (!result.ok && result.retryable) {
      setMessage(result.message);
      return;
    }
    attemptKey.current = null;
    setMessage(result.message);
    if (result.ok) router.refresh();
  }

  return (
    <div style={{ marginTop: 8 }}>
      <button className="btn secondary" type="button" onClick={run} disabled={pending || disabled}>
        {pending ? "Starting discovery…" : `Run discovery for ${label}`}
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
