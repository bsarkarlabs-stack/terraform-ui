"use server";

// Onboarding draft save, cancel and reload (K01, K05). The API decides the role and the version conflict.
import {
  DRAFT_CONFLICT,
  DRAFT_FORBIDDEN,
  validateOnboardingDraft,
} from "../../lib/onboarding";
import { DRAFT_UNAVAILABLE } from "../../lib/onboarding-draft-state";
import { disconnectOnboardingConnection } from "../../lib/api/onboarding-connections";
import { fail, SIGN_IN_TEXT } from "../../lib/actions/result";
import {
  cancelOnboardingDraft,
  getOnboardingDraft,
  saveOnboardingDraft,
  type OnboardingDraftOut,
} from "./draft-api";

export type DraftSaveResult =
  | { ok: true; draft: OnboardingDraftOut }
  | { ok: false; message: string; fields: Record<string, string> };

export type DraftCancelResult = { ok: true } | { ok: false; message: string; fields: Record<string, string> };

// access "forbidden" means the caller can no longer read the draft (role or membership removed). "unavailable" means
// the connection is down, so the editor keeps the unsaved input and offers a retry.
export type DraftReloadResult =
  | { ok: true; draft: OnboardingDraftOut }
  | { ok: false; access: "forbidden" | "unavailable" | "other"; message: string };

export async function saveOnboardingDraftAction(input: {
  slug: string;
  name: string;
  description: string;
  version: number;
}): Promise<DraftSaveResult> {
  const name = input.name.trim();
  const description = input.description.trim();
  const fields = validateOnboardingDraft({ name, description });
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const saved = await saveOnboardingDraft(input.slug, { name, description, version: input.version });
  if (!saved.ok) {
    if (saved.kind === "forbidden") return fail(DRAFT_FORBIDDEN);
    if (saved.kind === "unauthorized") return fail("Sign in to make this change.");
    if (saved.kind === "not_found") return fail("This project is not available to you.");
    if (saved.kind === "conflict") return fail(DRAFT_CONFLICT);
    if (saved.kind === "invalid") return fail("The platform did not accept these values.", saved.fields ?? {});
    return fail(DRAFT_UNAVAILABLE);
  }
  return { ok: true, draft: saved.data };
}

export async function cancelOnboardingDraftAction(input: { slug: string }): Promise<DraftCancelResult> {
  const cancelled = await cancelOnboardingDraft(input.slug);
  if (!cancelled.ok) {
    if (cancelled.kind === "forbidden") return fail(DRAFT_FORBIDDEN);
    if (cancelled.kind === "unauthorized") return fail("Sign in to make this change.");
    if (cancelled.kind === "not_found") return fail("This project is not available to you.");
    return fail("The draft could not be cancelled. Try again in a moment.");
  }
  return { ok: true };
}

export async function reloadOnboardingDraftAction(input: { slug: string }): Promise<DraftReloadResult> {
  const loaded = await getOnboardingDraft(input.slug);
  if (loaded.ok) return { ok: true, draft: loaded.data };
  if (loaded.kind === "forbidden") return { ok: false, access: "forbidden", message: DRAFT_FORBIDDEN };
  if (loaded.kind === "not_found") return { ok: false, access: "forbidden", message: "This project is not available to you." };
  if (loaded.kind === "unauthorized") return { ok: false, access: "other", message: SIGN_IN_TEXT };
  if (loaded.kind === "unavailable") return { ok: false, access: "unavailable", message: DRAFT_UNAVAILABLE };
  return { ok: false, access: "other", message: "The draft could not be loaded. Try again in a moment." };
}

export type ConnectionDisconnectResult = { ok: true; message: string } | { ok: false; message: string };

// K05: removes one connection reference of this project. Only the reference name goes; the API writes the audit row.
export async function disconnectConnectionAction(input: {
  slug: string;
  kind: string;
  label: string;
}): Promise<ConnectionDisconnectResult> {
  if (input.label.trim() === "" || input.kind.trim() === "") {
    return { ok: false, message: "This reference could not be removed. Reload the page and try again." };
  }
  const result = await disconnectOnboardingConnection(input.slug, input.kind, input.label);
  if (result.ok) return { ok: true, message: `Removed ${input.label}. It is no longer saved for this project.` };
  if (result.kind === "unauthorized") return { ok: false, message: SIGN_IN_TEXT };
  if (result.kind === "forbidden") return { ok: false, message: "Only a project admin can remove a connection reference." };
  if (result.kind === "not_found") return { ok: false, message: "This reference is no longer saved. Reload the page." };
  return { ok: false, message: "The reference could not be removed. Try again in a moment." };
}
