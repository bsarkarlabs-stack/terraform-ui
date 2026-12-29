"use client";

// Submit state and notices shared by the management forms (C3-1, C7-2, GAP-2). The server action decides the result;
// this only shows it. On success the page refreshes in the background, not with a full reload.
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { ManageResult } from "../lib/actions/result";

const UNAVAILABLE = "The change could not be saved. Try again in a moment.";

export function useSubmit() {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});

  // `failed` runs when the change did not happen, so the form can drop a value it showed optimistically.
  async function run(task: () => Promise<ManageResult>, done: string, after?: () => void, failed?: () => void) {
    if (pending) return;
    setPending(true);
    setMessage(null);
    setSuccess(null);
    try {
      const result = await task();
      if (result.ok) {
        setFields({});
        setSuccess(done);
        after?.();
        router.refresh();
        return;
      }
      failed?.();
      setFields(result.fields);
      setMessage(result.message);
    } catch {
      // A thrown error (not an API answer) must not leave the form stuck on "Saving…".
      failed?.();
      setMessage(UNAVAILABLE);
    } finally {
      setPending(false);
    }
  }

  return { pending, message, success, fields, run };
}

export function Notice({ message, success }: { message: string | null; success: string | null }) {
  return (
    <>
      {message && (
        <p role="alert" className="alert warn">
          {message}
        </p>
      )}
      {success && (
        <p role="status" className="alert success">
          {success}
        </p>
      )}
    </>
  );
}
