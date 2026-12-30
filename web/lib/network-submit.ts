// What a network form shows after the API answers (A02). Pure, so it is unit tested.
import type { ApiResult } from "./api/client";
import type { RequestOut } from "./api/types";
import { REFUSED, refusalFor } from "./refusal";

export const SUMMARY_MAX = 200;
export const KEY_PATTERN = /^[A-Za-z0-9-]{8,64}$/;

export type FormCheck =
  | { status: "valid" }
  | { status: "invalid"; errors: Record<string, string> }
  | { status: "unavailable"; message: string };

export type SubmitResult =
  | { ok: true; href: string }
  | { ok: false; message: string; fields: Record<string, string> };

export function checkOutcome(result: ApiResult<{ valid: boolean; errors: Record<string, string> }>): FormCheck {
  if (result.ok) return result.data.valid ? { status: "valid" } : { status: "invalid", errors: result.data.errors };
  if (result.kind === "invalid" && result.fields) return { status: "invalid", errors: result.fields };
  if (result.kind === "not_found") return { status: "unavailable", message: "This VPC is not available to you for this target." };
  return { status: "unavailable", message: "The check could not be done. Try again in a moment." };
}

export function summaryError(summary: string): string | null {
  const text = summary.trim();
  if (text.length < 3) return "Enter a short summary (at least 3 characters).";
  return text.length > SUMMARY_MAX ? `Keep the summary under ${SUMMARY_MAX} characters.` : null;
}

export function submitOutcome(slug: string, created: ApiResult<RequestOut>): SubmitResult {
  if (created.ok) {
    return { ok: true, href: `/requests/${encodeURIComponent(created.data.code)}?project=${encodeURIComponent(slug)}` };
  }
  const fail = (message: string, fields: Record<string, string> = {}): SubmitResult => ({ ok: false, message, fields });
  const refused = refusalFor(created);
  if (refused) return fail(refused.message, refused.fields);
  if (created.kind === "invalid") return fail(REFUSED);
  if (created.kind === "conflict") {
    return fail("This change is already open for this target, or this attempt was sent with different values.");
  }
  if (created.kind === "not_found") return fail("This project, target or VPC is not available to you.");
  if (created.kind === "forbidden") return fail("Your role in this project does not allow creating changes.");
  return fail("The change could not be sent. Try again in a moment.");
}
