"use server";

// Create Project wizard actions (server only). The API decides every rule and every write. These checks only give
// early, clear messages. Saving never creates a project; creating one needs the platform admin right on the API.
import { fail } from "@/lib/actions/result";
import {
  createDraft,
  createProjectFromDraft,
  saveDraft,
  validateDraft,
  type CreatedProject,
  type DraftPayload,
  type DraftValidation,
} from "@/lib/api/project-drafts";
import { projectQuery } from "@/lib/project-session";
import { createConflictMessage } from "@/components/project-wizard/payload";

export type WizardResult<T = object> = ({ ok: true } & T) | { ok: false; message: string; fields: Record<string, string> };

export async function saveDraftAction(input: {
  id: string | null;
  name: string;
  step: number;
  payload: DraftPayload;
}): Promise<WizardResult<{ id: string; savedAt: string }>> {
  const name = input.name.trim();
  if (name.length > 120) return fail("Keep the draft name under 120 characters.", { name: "Too long." });
  if (!Number.isInteger(input.step) || input.step < 1 || input.step > 9) return fail("Choose a step from 1 to 9.");
  const body = { name, step: input.step, payload: input.payload };
  const saved = input.id ? await saveDraft(input.id, body) : await createDraft(body);
  if (!saved.ok) {
    if (saved.kind === "not_found") return fail("This draft was not found.");
    if (saved.kind === "conflict") return fail("This draft already created its project and can no longer change.");
    if (saved.kind === "invalid") return fail("The draft was not saved. Check the values and try again.", saved.fields ?? {});
    return fail("The draft could not be saved. Try again in a moment.");
  }
  return { ok: true, id: saved.data.id, savedAt: saved.data.updated_at };
}

export async function validateDraftAction(id: string): Promise<WizardResult<{ result: DraftValidation }>> {
  const checked = await validateDraft(id);
  if (!checked.ok) return fail("The draft could not be checked. Try again in a moment.");
  return { ok: true, result: checked.data };
}

export async function createProjectAction(id: string): Promise<WizardResult<{ href: string; created: CreatedProject }>> {
  const created = await createProjectFromDraft(id);
  if (!created.ok) {
    if (created.kind === "forbidden") return fail("Only a platform admin can create a project.");
    if (created.kind === "conflict") return fail(createConflictMessage(created.detail));
    if (created.kind === "invalid") return fail("Some steps still have problems. Fix them and check again.");
    if (created.kind === "not_found") return fail("This draft was not found.");
    return fail("The project could not be created. Try again in a moment.");
  }
  return {
    ok: true,
    href: `/projects/${encodeURIComponent(created.data.slug)}?${projectQuery(created.data.slug)}`,
    created: created.data,
  };
}
