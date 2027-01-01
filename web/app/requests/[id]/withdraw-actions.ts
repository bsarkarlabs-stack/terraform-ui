"use server";

// Withdraw a change request (D-043). Server-only: the browser sends the ids and the reason here. The API checks the
// caller (creator or project admin) and the state. Failures show fixed text, never the API's own message.
import { withdrawRequest } from "@/lib/api/withdraw";
import { withdrawReasonError } from "@/lib/withdraw";

export type WithdrawResult = { ok: true; message: string } | { ok: false; message: string };

const SIGN_IN = "Sign in to withdraw this request.";
const FORBIDDEN = "Only the request creator or a project admin can withdraw this request.";
const NOT_FOUND = "This request is not available to you.";
const CONFLICT = "This request can no longer be withdrawn. Reload the page to see its current state.";
const UNAVAILABLE = "The request could not be withdrawn. Try again in a moment.";

function failureText(kind: string): string {
  if (kind === "unauthorized") return SIGN_IN;
  if (kind === "forbidden") return FORBIDDEN;
  if (kind === "not_found") return NOT_FOUND;
  if (kind === "conflict") return CONFLICT;
  return UNAVAILABLE;
}

export async function withdrawRequestAction(input: {
  slug: string;
  code: string;
  reason: string;
}): Promise<WithdrawResult> {
  const problem = withdrawReasonError(input.reason);
  if (problem) return { ok: false, message: problem };
  const result = await withdrawRequest(input.slug, input.code, input.reason.trim());
  if (!result.ok) return { ok: false, message: failureText(result.kind) };
  return { ok: true, message: "Request withdrawn. Its history is kept; the workspace was discarded." };
}
