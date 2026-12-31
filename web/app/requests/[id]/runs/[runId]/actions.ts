"use server";

// Retry of one failed simulated run (G04). Server-only. The API refuses a retry that is not allowed and never repeats
// a run blindly. Failures show fixed text, never the API's own message.
import { retryRequestRun } from "@/lib/api/plan-review";
import { RETRY_UNAVAILABLE } from "@/lib/plan-review";

export type RunRetryResult = { ok: true; message: string } | { ok: false; message: string };

const KEY_PATTERN = /^[A-Za-z0-9-]{8,64}$/;

export async function retryRunAction(input: {
  slug: string;
  code: string;
  runId: string;
  idempotencyKey: string;
}): Promise<RunRetryResult> {
  if (!KEY_PATTERN.test(input.idempotencyKey) || input.runId.trim() === "") {
    return { ok: false, message: "The form could not be sent. Reload the page and try again." };
  }
  const result = await retryRequestRun(input.slug, input.code, input.runId, input.idempotencyKey);
  if (result.ok) return { ok: true, message: "Retry started. Reload the page to see the new run." };
  if (result.kind === "unauthorized") return { ok: false, message: "Sign in to make this change." };
  if (result.kind === "forbidden") return { ok: false, message: "Your role cannot retry this run. Ask a project approver." };
  if (result.kind === "conflict") return { ok: false, message: "This run cannot be retried now. Reload the page." };
  if (result.kind === "not_found") return { ok: false, message: "This run is not available to you." };
  return { ok: false, message: RETRY_UNAVAILABLE };
}
