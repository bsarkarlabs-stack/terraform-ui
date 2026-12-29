// Result shape and API-failure wording shared by the server actions. Not a server-action module: "use server" files
// may export only async functions, so the plain helpers live here. Server-only.
import type { ApiFailure } from "../api/client";

export type ManageResult = { ok: true } | { ok: false; message: string; fields: Record<string, string> };

export function fail(message: string, fields: Record<string, string> = {}): Extract<ManageResult, { ok: false }> {
  return { ok: false, message, fields };
}

// Maps an API failure to a fixed message. A business-rule refusal shows the API's own reason text (GAP-3), so the
// form and the API say the same thing. Every other failure keeps the fixed wording. A form that has its own duplicate
// wording (GAP-2 targets and stacks) passes it as `conflictText`; the general conflict wording is the default.
export function explainFailure(failure: ApiFailure, what: string, conflictText?: string): ManageResult {
  if (failure.kind === "forbidden") return fail(`Your role in this project does not allow ${what}.`);
  if (failure.kind === "not_found") return fail("This project is not available to you.");
  if (failure.kind === "conflict" && conflictText) return fail(conflictText);
  if (failure.kind === "conflict") {
    return fail(
      "The platform refused this change: it conflicts with the current state (the last project admin cannot be removed or demoted, or the name is already used).",
    );
  }
  if (failure.kind === "invalid" && failure.refusal) {
    const { field, reason } = failure.refusal;
    return fail(reason, { [field]: reason });
  }
  if (failure.kind === "invalid") return fail("The platform did not accept these values.", failure.fields ?? {});
  return fail("The change could not be saved. Try again in a moment.");
}
