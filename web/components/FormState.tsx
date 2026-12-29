"use client";

// Submit state and notices shared by the management forms (C3-1, C7-2, GAP-2). The server action decides the result;
// this only shows it. On success the page refreshes in the background, not with a full reload.
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { ManageResult } from "../lib/actions/result";

export function useSubmit() {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});

  async function run(task: () => Promise<ManageResult>, done: string, after?: () => void) {
    if (pending) return;
    setPending(true);
    setMessage(null);
    setSuccess(null);
    const result = await task();
    setPending(false);
    if (result.ok) {
      setFields({});
      setSuccess(done);
      after?.();
      router.refresh();
      return;
    }
    setFields(result.fields);
    setMessage(result.message);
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
