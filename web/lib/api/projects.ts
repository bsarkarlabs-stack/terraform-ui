// Projects and targets (C1-2). Server-only. Every project-scoped call carries the slug (A6).
import { apiGet, segment, type ApiResult } from "./client";
import type { ProjectOut, TargetOut } from "./types";

export function listProjects(): Promise<ApiResult<ProjectOut[]>> {
  return apiGet<ProjectOut[]>("/api/v1/projects");
}

export function getProject(slug: string): Promise<ApiResult<ProjectOut>> {
  return apiGet<ProjectOut>(`/api/v1/projects/${segment(slug)}`);
}

export function listTargets(slug: string): Promise<ApiResult<TargetOut[]>> {
  return apiGet<TargetOut[]>(`/api/v1/projects/${segment(slug)}/targets`);
}
