// Projects and targets (C1-2, C2-3, C2-4). Server-only. Every project-scoped call carries the slug (A6).
import { apiGet, apiPatch, apiPost, segment, type ApiResult } from "./client";
import type { MeOut, ProjectCreateIn, ProjectOut, ProjectUpdateIn, TargetOut } from "./types";

export function getMe(): Promise<ApiResult<MeOut>> {
  return apiGet<MeOut>("/api/v1/me");
}

export function listProjects(): Promise<ApiResult<ProjectOut[]>> {
  return apiGet<ProjectOut[]>("/api/v1/projects");
}

export function getProject(slug: string): Promise<ApiResult<ProjectOut>> {
  return apiGet<ProjectOut>(`/api/v1/projects/${segment(slug)}`);
}

// Platform admin only (C2-1). The API refuses everyone else with 403.
export function createProject(body: ProjectCreateIn): Promise<ApiResult<ProjectOut>> {
  return apiPost<ProjectOut>("/api/v1/projects", body);
}

// Project admin only (C2-4). The API refuses everyone else with 403 and checks the same rule.
export function updateProject(slug: string, body: ProjectUpdateIn): Promise<ApiResult<ProjectOut>> {
  return apiPatch<ProjectOut>(`/api/v1/projects/${segment(slug)}`, body);
}

export function listTargets(slug: string): Promise<ApiResult<TargetOut[]>> {
  return apiGet<TargetOut[]>(`/api/v1/projects/${segment(slug)}/targets`);
}
