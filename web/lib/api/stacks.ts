// Read-only stack list (D-031, C7). Server-only. GET /api/v1/projects/{slug}/stacks returns StackOut for project
// members of that project. Others get the same 404 as an unknown project. The browser never sends this call.
import { apiGet, segment, type ApiResult } from "./client";
import type { StackOut } from "./targets";

export type { StackOut };

// C7: members only; limited to the project in the path. Success is a list of target_key, source_dir, state_key_ref, status.
export function listStacks(slug: string): Promise<ApiResult<StackOut[]>> {
  return apiGet<StackOut[]>(`/api/v1/projects/${segment(slug)}/stacks`);
}
