// Environment targets and stacks (GAP-1, web part). Server-only. The API (GAP-1, branch gap/backend-followup) is the
// source of truth. Contract confirmed by the leader on gap/backend-followup (f551fcc): the fields below are the wire
// names. The browser never sends a project, account or ID value that the server did not hand it.
import { apiPost, segment, type ApiResult } from "./client";
import type { TargetOut } from "./types";

export type TargetIn = {
  key: string;
  label: string;
  aws_account_label: string;
  environment: string;
  region_label: string;
  branch: string;
};

export type StackIn = {
  target_key: string;
  source_dir: string;
  repository_label: string | null;
  state_key_ref: string | null;
};

export type StackOut = { target_key: string; source_dir: string; state_key_ref: string | null; status: string };

// GAP-1 call site: POST /api/v1/projects/{slug}/targets. Project admin only (403 for everyone else). A 400 with
// {"detail": {"field", "reason"}} for a bad field (including an unknown aws_account_label), a 422 for an unknown field,
// a 409 with a string detail for a duplicate key. Success answers 201 with key, label, environment, region_label, status.
export function postTarget(slug: string, body: TargetIn): Promise<ApiResult<TargetOut>> {
  return apiPost<TargetOut>(`/api/v1/projects/${segment(slug)}/targets`, body);
}

// GAP-1 call site: POST /api/v1/projects/{slug}/stacks. Project admin only (403 for everyone else). A 400 with
// {"detail": {"field", "reason"}} for target_key, source_dir (not a root stack of the verified source),
// repository_label or an invalid state_key_ref. A 409 with a string detail for a duplicate (target_key, source_dir) or
// a duplicate state_key_ref. Success answers 201 with target_key, source_dir, state_key_ref, status.
export function postStack(slug: string, body: StackIn): Promise<ApiResult<StackOut>> {
  return apiPost<StackOut>(`/api/v1/projects/${segment(slug)}/stacks`, body);
}
