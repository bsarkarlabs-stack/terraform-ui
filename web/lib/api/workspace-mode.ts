// Per-project workspace mode (flag workspace_mode). The API decides every permission; the UI only shows the choice.
import { apiGet, apiPut, segment, type ApiResult } from "./client";

export type WorkspaceMode = "isolated" | "worktree";

export type WorkspaceModeOut = { mode: WorkspaceMode };

export function getWorkspaceMode(slug: string): Promise<ApiResult<WorkspaceModeOut>> {
  return apiGet<WorkspaceModeOut>(`/api/v1/projects/${segment(slug)}/workspace-mode`);
}

export function setWorkspaceMode(slug: string, mode: WorkspaceMode): Promise<ApiResult<WorkspaceModeOut>> {
  return apiPut<WorkspaceModeOut>(`/api/v1/projects/${segment(slug)}/workspace-mode`, { mode });
}
