// Stack list and create (D-031, C7, K02). Server-only. GET returns StackOut for project members of that project.
// POST accepts an optional depends_on. The browser never sends these calls. web/lib/api/targets.ts stays unchanged.
import { apiGet, apiPost, segment, type ApiResult } from "./client";
import type { StackOut } from "./targets";

export type StackListItem = StackOut & { depends_on?: string | null };

export type StackCreateIn = {
  target_key: string;
  source_dir: string;
  repository_label: string | null;
  state_key_ref: string | null;
  depends_on: string | null;
};

// C7: members only; limited to the project in the path. Success is a list of target_key, source_dir, state_key_ref, status.
export function listStacks(slug: string): Promise<ApiResult<StackListItem[]>> {
  return apiGet<StackListItem[]>(`/api/v1/projects/${segment(slug)}/stacks`);
}

// K02: POST /api/v1/projects/{slug}/stacks. Optional depends_on is target-key:source-folder. A cycle is 400 on depends_on.
export function postStack(slug: string, body: StackCreateIn): Promise<ApiResult<StackListItem>> {
  return apiPost<StackListItem>(`/api/v1/projects/${segment(slug)}/stacks`, body);
}
