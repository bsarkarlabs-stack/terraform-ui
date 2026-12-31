"use server";

// Workspace mode for one project (isolated or worktree). Server-only. Flag workspace_mode. The API decides who may
// change it (project admin only); a change applies to the next claim, not to a claim already made.
import { setWorkspaceMode, type WorkspaceMode } from "@/lib/api/workspace-mode";
import { featureEnabled } from "@/lib/features";
import { explainFailure, fail, type ManageResult } from "@/lib/actions/result";

export type WorkspaceModeResult = { ok: true; mode: WorkspaceMode } | Extract<ManageResult, { ok: false }>;

const UNAVAILABLE = "Workspace mode is not available.";

export async function setWorkspaceModeAction(input: { slug: string; mode: string }): Promise<WorkspaceModeResult> {
  if (!(await featureEnabled("workspace_mode"))) return fail(UNAVAILABLE);
  if (input.mode !== "isolated" && input.mode !== "worktree") return fail("Choose isolated or worktree.");
  const result = await setWorkspaceMode(input.slug, input.mode);
  if (!result.ok) {
    if (result.kind === "not_found") return fail(UNAVAILABLE);
    return explainFailure(result, "changing the workspace mode") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, mode: result.data.mode };
}
