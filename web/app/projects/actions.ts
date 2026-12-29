"use server";

// Project create and settings (C2-3, C2-4). Server-only. The API makes the decision (platform admin to create,
// project admin to change settings). These checks only give the person early, clear messages.
import { fail } from "@/lib/actions/result";
import { createProject, updateProject } from "@/lib/api/projects";
import { projectQuery } from "@/lib/project-session";

export type ProjectResult =
  | { ok: true; href: string }
  | { ok: false; message: string; fields: Record<string, string> };

const SLUG = /^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$/;
const POLICY = /^[a-z0-9][a-z0-9_-]{0,63}$/;

export async function createProjectAction(input: { slug: string; name: string; description: string }): Promise<ProjectResult> {
  const slug = input.slug.trim();
  const name = input.name.trim();
  const description = input.description.trim();
  const fields: Record<string, string> = {};
  if (!SLUG.test(slug)) fields.slug = "Use 3 to 64 lowercase letters, digits or dashes, starting and ending with a letter or digit.";
  if (name === "" || name.length > 120) fields.name = "Enter a name of up to 120 characters.";
  if (description.length > 500) fields.description = "Keep the description under 500 characters.";
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const created = await createProject({ slug, name, description });
  if (!created.ok) {
    if (created.kind === "forbidden") return fail("Only a platform admin can create a project.");
    // The API answers 409 for a duplicate slug (the short name in links), not for a duplicate name.
    if (created.kind === "conflict") return fail("A project with this slug already exists.", { slug: "Already used." });
    if (created.kind === "invalid") return fail("The platform did not accept these values.", created.fields ?? {});
    return fail("The project could not be created. Try again in a moment.");
  }
  return { ok: true, href: `/projects/${encodeURIComponent(created.data.slug)}?${projectQuery(created.data.slug)}` };
}

export async function updateProjectAction(input: {
  slug: string;
  name: string;
  description: string;
  policyLabel: string;
}): Promise<ProjectResult> {
  const name = input.name.trim();
  const description = input.description.trim();
  const policyLabel = input.policyLabel.trim();
  const fields: Record<string, string> = {};
  if (name === "" || name.length > 120) fields.name = "Enter a name of up to 120 characters.";
  if (description.length > 500) fields.description = "Keep the description under 500 characters.";
  if (!POLICY.test(policyLabel)) fields.policy_label = "Use lowercase letters, digits, dashes or underscores.";
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const saved = await updateProject(input.slug, { name, description, policy_label: policyLabel });
  if (!saved.ok) {
    if (saved.kind === "forbidden") return fail("Only a project admin can change these settings.");
    if (saved.kind === "not_found") return fail("This project is not available to you.");
    if (saved.kind === "invalid") return fail("The platform did not accept these values.", saved.fields ?? {});
    return fail("The settings could not be saved. Try again in a moment.");
  }
  return { ok: true, href: `/projects/${encodeURIComponent(input.slug)}?${projectQuery(input.slug)}` };
}
