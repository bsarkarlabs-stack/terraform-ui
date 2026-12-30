"use client";

// Review then submit (A02). The review belongs to one exact set of values: any edit closes it. One idempotency key per
// distinct set of values, so a double click or a retry cannot create two requests.
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { newIdempotencyKey } from "@/components/idempotency-key";
import type { SubmitResult } from "@/lib/network-submit";

export function useReviewedSubmit(valuesKey: string) {
  const router = useRouter();
  const [reviewed, setReviewed] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<{ key: string; message: string; fields: Record<string, string> } | null>(null);
  const attempt = useRef<{ values: string; key: string } | null>(null);
  const current = failure?.key === valuesKey ? failure : null;

  async function submit(send: (idempotencyKey: string) => Promise<SubmitResult>) {
    if (pending) return;
    if (attempt.current?.values !== valuesKey) attempt.current = { values: valuesKey, key: newIdempotencyKey() };
    setPending(true);
    setFailure(null);
    let navigating = false;
    try {
      const result = await send(attempt.current.key);
      if (result.ok) {
        navigating = true; // stays pending until the next page opens
        router.push(result.href);
        return;
      }
      setFailure({ key: valuesKey, message: result.message, fields: result.fields });
    } catch {
      setFailure({ key: valuesKey, message: "The change could not be sent. Try again in a moment.", fields: {} });
    } finally {
      if (!navigating) setPending(false);
    }
  }

  return {
    reviewing: reviewed === valuesKey,
    review: () => setReviewed(valuesKey),
    close: () => setReviewed(null),
    submit,
    pending,
    message: current?.message ?? null,
    fields: current?.fields ?? {},
  };
}
