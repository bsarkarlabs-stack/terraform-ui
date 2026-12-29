// Result shape and API-failure wording shared by the server actions. Not a server-action module: "use server" files
// may export only async functions, so the plain helpers live here. Server-only.
import type { ApiFailure } from "../api/client";

export type ManageResult = { ok: true } | { ok: false; message: string; fields: Record<string, string> };

export function fail(message: string, fields: Record<string, string> = {}): Extract<ManageResult, { ok: false }> {
  return { ok: false, message, fields };
}

// The API answers 409 for a project whose slug is already used (the API's duplicate check is on the slug, not the name).
export const PROJECT_SLUG_TAKEN = "A project with this slug already exists.";

// The text a field shows when the API refuses its value. The API's reason is not shown (web security review, low item 3):
// it is written to the server log, and the form shows this fixed copy, the same as a 422 field error.
export const FIELD_REFUSED_TEXT = "Check this value.";
export const REFUSED_VALUES_TEXT = "The platform did not accept these values.";
// Shown when the API answers 401: the caller has no identity the API accepts. The web has no login of its own yet
// (decision D2 is open), so the API's answer is the only login check, and the change is not reported as saved.
export const SIGN_IN_TEXT = "Sign in to make this change.";

// Maps an API failure to a fixed message. A business-rule refusal names its field, and the API's reason for it goes to
// the server log only. Every other failure keeps the fixed wording. A form that has its own duplicate wording (GAP-2
// targets and stacks) passes it as `conflictText`; the general conflict wording is the default. A 404 means the project
// is not visible to the caller, unless the action names the missing thing (`notFoundText`): a role change or a removal
// answers 404 when the member is not in the project.
export function explainFailure(
  failure: ApiFailure,
  what: string,
  conflictText?: string,
  notFoundText?: string,
): ManageResult {
  if (failure.kind === "unauthorized") return fail(SIGN_IN_TEXT);
  if (failure.kind === "forbidden") return fail(`Your role in this project does not allow ${what}.`);
  if (failure.kind === "not_found") return fail(notFoundText ?? "This project is not available to you.");
  if (failure.kind === "conflict" && conflictText) return fail(conflictText);
  if (failure.kind === "conflict") {
    return fail(
      "The platform refused this change: it conflicts with the current state (the last project admin cannot be removed or demoted, or the name is already used).",
    );
  }
  if (failure.kind === "invalid" && failure.refusal) {
    const { field, reason } = failure.refusal;
    // Server log only: the raw reason stays out of the page (the browser never receives this line).
    console.error(`[manage] API refused field "${field}": ${reason}`);
    return fail(REFUSED_VALUES_TEXT, { [field]: FIELD_REFUSED_TEXT });
  }
  if (failure.kind === "invalid") return fail("The platform did not accept these values.", failure.fields ?? {});
  return fail("The change could not be saved. Try again in a moment.");
}
