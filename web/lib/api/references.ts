// Connections by reference (C3-1) and project members (C7-1, C7-2, C7-4). Server-only.
// The API stores names only. It refuses IDs, ARNs and secret-looking values, and the portal never sends them.
import { apiCall, apiGet, apiPatch, apiPost, segment, type ApiResult } from "./client";

export type ReferenceIn = { label: string; environment?: string; account_ref?: string; read_role_ref?: string | null };

export type MemberOut = { login: string; display_name: string; role: string };

export const PROJECT_ROLES = ["viewer", "requester", "approver", "auditor", "admin"] as const;
export type ProjectRoleName = (typeof PROJECT_ROLES)[number];

export type ReferenceOut = { label: string; status: string };

export function postAwsAccount(
  slug: string,
  body: { label: string; environment: string; account_ref: string; read_role_ref: string | null },
): Promise<ApiResult<ReferenceOut>> {
  return apiPost<ReferenceOut>(`/api/v1/projects/${segment(slug)}/aws-accounts`, body);
}

export function postRepository(
  slug: string,
  body: { label: string; repo_ref: string; default_branch: string },
): Promise<ApiResult<ReferenceOut>> {
  return apiPost<ReferenceOut>(`/api/v1/projects/${segment(slug)}/repositories`, body);
}

// Names only from the installation's source registry (D6). Paths are never sent to the portal.
export function listSourceNames(slug: string): Promise<ApiResult<{ names: string[] }>> {
  return apiGet<{ names: string[] }>(`/api/v1/projects/${segment(slug)}/source-registry`);
}

export function linkRepositorySource(
  slug: string,
  label: string,
  sourceName: string | null,
): Promise<ApiResult<{ label: string; source_name: string | null }>> {
  return apiPatch<{ label: string; source_name: string | null }>(
    `/api/v1/projects/${segment(slug)}/repositories/${segment(label)}/source`,
    { source_name: sourceName },
  );
}

export function listMembers(slug: string): Promise<ApiResult<MemberOut[]>> {
  return apiGet<MemberOut[]>(`/api/v1/projects/${segment(slug)}/members`);
}

export function addMember(slug: string, login: string, role: ProjectRoleName): Promise<ApiResult<MemberOut>> {
  return apiPost<MemberOut>(`/api/v1/projects/${segment(slug)}/members`, { login, role });
}

export function changeMemberRole(slug: string, login: string, role: ProjectRoleName): Promise<ApiResult<MemberOut>> {
  return apiPatch<MemberOut>(`/api/v1/projects/${segment(slug)}/members/${segment(login)}`, { role });
}

// DELETE returns 204, which apiCall maps to undefined data.
export function removeMember(slug: string, login: string): Promise<ApiResult<undefined>> {
  return apiCall<undefined>("DELETE", `/api/v1/projects/${segment(slug)}/members/${segment(login)}`);
}
