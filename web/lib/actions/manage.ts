"use server";

// Server actions for connections by reference and project members (C3-1, C7-2, C7-4). Server-only.
// Every action here changes data, so every one goes to the API, which checks the caller's identity on each write
// route (current_identity) and answers 401 when there is none. A 401 is shown as "Sign in to make this change." and
// is never reported as saved. The web has no login of its own yet (D2 is open).
// The API decides every permission and every refusal. Each action returns a fixed message, the field names, and fixed
// field copy. The API's refusal reason is logged on the server and not shown (web security review, low item 3).
// Local checks use the same rules as the API.
import {
  addMember,
  changeMemberRole,
  postAwsAccount,
  postRepository,
  removeMember,
  PROJECT_ROLES,
  type ProjectRoleName,
} from "../api/references";
import { roleRefRefusal } from "../reference-rules";
import { ENVIRONMENTS } from "../target-stack-form";
import { explainFailure, fail, type ManageResult } from "./result";

export type { ManageResult } from "./result";

const REPO_REF = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
// The same rule as BRANCH_PATTERN in api/app/routers/project_admin_api.py (1 to 120 characters).
const BRANCH = /^[A-Za-z0-9._/-]{1,120}$/;
// The same rule as LOGIN_PATTERN in api/app/routers/project_admin_api.py.
const LOGIN = /^[A-Za-z0-9._-]{1,64}$/;
// For a role change or a removal, a 404 means the member is missing from the project.
const MEMBER_NOT_FOUND = "This member is not in this project.";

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
  const roleRefusal = roleRefRefusal(readRoleRef);
  if (roleRefusal) fields.read_role_ref = roleRefusal;
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const saved = await postAwsAccount(input.slug, {
    label,
    environment: input.environment,
    account_ref: accountRef,
    read_role_ref: readRoleRef === "" ? null : readRoleRef,
  });
  return saved.ok ? { ok: true } : explainFailure(saved, "adding an AWS account");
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
  return saved.ok ? { ok: true } : explainFailure(saved, "adding a repository");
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
  return saved.ok ? { ok: true } : explainFailure(saved, "adding members");
}

export async function changeMemberRoleAction(input: { slug: string; login: string; role: string }): Promise<ManageResult> {
  const role = parseRole(input.role);
  if (!role) return fail("Choose a role.", { role: "Choose a role." });
  const saved = await changeMemberRole(input.slug, input.login, role);
  return saved.ok ? { ok: true } : explainFailure(saved, "changing roles", undefined, MEMBER_NOT_FOUND);
}

export async function removeMemberAction(input: { slug: string; login: string }): Promise<ManageResult> {
  const saved = await removeMember(input.slug, input.login);
  return saved.ok ? { ok: true } : explainFailure(saved, "removing members", undefined, MEMBER_NOT_FOUND);
}
