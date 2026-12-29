// Environment targets and stacks (GAP-1, web part). Server-only. The API (developer-02, GAP-1) is the source of truth.
// PROVISIONAL CONTRACT: the request and response fields below are written from the table schema and must be checked
// against the final GAP-1 API by the Tech Lead before merge. The browser never sends a project, account or ID value
// that the server did not hand it.
import { apiPost, segment, type ApiResult } from "./client";
import type { TargetOut } from "./types";

export type TargetIn = {
  label: string;
  aws_account_label: string;
  environment: string;
  region_label: string;
  branch: string;
  state_key_ref: string | null;
};

export type StackIn = {
  target_key: string;
  source_dir: string;
  state_key_ref: string | null;
};

export type StackOut = { target_key: string; source_dir: string; status: string };

// Project admin only. The API refuses everyone else with 403.
export function postTarget(slug: string, body: TargetIn): Promise<ApiResult<TargetOut>> {
  return apiPost<TargetOut>(`/api/v1/projects/${segment(slug)}/targets`, body);
}

// Project admin only. The API refuses a folder that is not in the verified source.
export function postStack(slug: string, body: StackIn): Promise<ApiResult<StackOut>> {
  return apiPost<StackOut>(`/api/v1/projects/${segment(slug)}/stacks`, body);
}
