"use server";

// Onboarding draft save and cancel (K01). The API decides the role and the version conflict.
import {
  DRAFT_CONFLICT,
  DRAFT_FORBIDDEN,
  validateOnboardingDraft,
} from "../../lib/onboarding";
import { fail } from "../../lib/actions/result";
import { cancelOnboardingDraft, saveOnboardingDraft, type OnboardingDraftOut } from "./draft-api";

export type DraftSaveResult =
  | { ok: true; draft: OnboardingDraftOut }
  | { ok: false; message: string; fields: Record<string, string> };

export type DraftCancelResult = { ok: true } | { ok: false; message: string; fields: Record<string, string> };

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
    return fail("The draft could not be saved. Try again in a moment.");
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
