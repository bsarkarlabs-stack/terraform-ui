"use server";

// Server actions for connections by reference and project members (C3-1, C7-2, C7-4). Server-only.
// The API decides every permission and every refusal. Each action returns a fixed message and field names only.
import type { ApiFailure } from "@/lib/api/client";
import {
  addMember,
  changeMemberRole,
  postAwsAccount,
  postRepository,
  removeMember,
  PROJECT_ROLES,
  type ProjectRoleName,
} from "@/lib/api/references";

export type ManageResult = { ok: true } | { ok: false; message: string; fields: Record<string, string> };

const ENVIRONMENTS = ["uat", "staging", "production", "other"] as const;
const REPO_REF = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const BRANCH = /^[A-Za-z0-9._/-]{1,100}$/;
const LOGIN = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/;

function fail(message: string, fields: Record<string, string> = {}): ManageResult {
  return { ok: false, message, fields };
}

function explain(failure: ApiFailure, what: string): ManageResult {
  if (failure.kind === "forbidden") return fail(`Your role in this project does not allow ${what}.`);
  if (failure.kind === "not_found") return fail("This project is not available to you.");
  if (failure.kind === "conflict") {
    return fail(
      "The platform refused this change: it conflicts with the current state (the last project admin cannot be removed or demoted, or the name is already used).",
    );
  }
  if (failure.kind === "invalid") return fail("The platform did not accept these values.", failure.fields ?? {});
  return fail("The change could not be saved. Try again in a moment.");
}

export async function addAwsAccountAction(input: {
  slug: string;
  label: string;
  environment: string;
  accountRef: string;
  readRoleRef: string;
}): Promise<ManageResult> {
  const label = input.label.trim();
  const accountRef = input.accountRef.trim();
  const readRoleRef = input.readRoleRef.trim();
  const fields: Record<string, string> = {};
  if (label === "" || label.length > 120) fields.label = "Enter a label of up to 120 characters.";
  if (!(ENVIRONMENTS as readonly string[]).includes(input.environment)) fields.environment = "Choose an environment.";
  if (accountRef === "" || accountRef.length > 120) fields.account_ref = "Enter a reference name, not an account number.";
  if (readRoleRef.length > 120) fields.read_role_ref = "Keep the reference name under 120 characters.";
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const saved = await postAwsAccount(input.slug, {
    label,
    environment: input.environment,
    account_ref: accountRef,
    read_role_ref: readRoleRef === "" ? null : readRoleRef,
  });
  return saved.ok ? { ok: true } : explain(saved, "adding an AWS account");
}

export async function addRepositoryAction(input: {
  slug: string;
  label: string;
  repoRef: string;
  defaultBranch: string;
}): Promise<ManageResult> {
  const label = input.label.trim();
  const repoRef = input.repoRef.trim();
  const branch = input.defaultBranch.trim() || "main";
  const fields: Record<string, string> = {};
  if (label === "" || label.length > 120) fields.label = "Enter a label of up to 120 characters.";
  if (!REPO_REF.test(repoRef)) fields.repo_ref = "Use owner/name.";
  if (!BRANCH.test(branch)) fields.default_branch = "Use a valid branch name.";
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const saved = await postRepository(input.slug, { label, repo_ref: repoRef, default_branch: branch });
  return saved.ok ? { ok: true } : explain(saved, "adding a repository");
}

function parseRole(role: string): ProjectRoleName | null {
  return (PROJECT_ROLES as readonly string[]).includes(role) ? (role as ProjectRoleName) : null;
}

export async function addMemberAction(input: { slug: string; login: string; role: string }): Promise<ManageResult> {
  const login = input.login.trim();
  const role = parseRole(input.role);
  const fields: Record<string, string> = {};
  if (!LOGIN.test(login)) fields.login = "Enter an existing user's login.";
  if (!role) fields.role = "Choose a role.";
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const saved = await addMember(input.slug, login, role as ProjectRoleName);
  return saved.ok ? { ok: true } : explain(saved, "adding members");
}

export async function changeMemberRoleAction(input: { slug: string; login: string; role: string }): Promise<ManageResult> {
  const role = parseRole(input.role);
  if (!role) return fail("Choose a role.", { role: "Choose a role." });
  const saved = await changeMemberRole(input.slug, input.login, role);
  return saved.ok ? { ok: true } : explain(saved, "changing roles");
}

export async function removeMemberAction(input: { slug: string; login: string }): Promise<ManageResult> {
  const saved = await removeMember(input.slug, input.login);
  return saved.ok ? { ok: true } : explain(saved, "removing members");
}
