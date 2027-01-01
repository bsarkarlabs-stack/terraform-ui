// J01 background run: API calls for one request (feature background_runs). Server-only. The API checks the flag, the
// project role and the request's visibility on every call; the page only shows what the API allows.
import { apiGet, apiPost, segment, type ApiResult } from "./client";
import type { BackgroundJob, RunOutcome } from "../background-job";

function path(slug: string, code: string, suffix = ""): string {
  return `/api/v1/projects/${segment(slug)}/requests/${segment(code)}/background-job${suffix}`;
}

// The API answers 404 when the request has no background job yet. The page treats that as "no job", not as an error.
export function getBackgroundJob(slug: string, code: string): Promise<ApiResult<BackgroundJob>> {
  return apiGet<BackgroundJob>(path(slug, code));
}

export function queueBackgroundJob(slug: string, code: string): Promise<ApiResult<BackgroundJob>> {
  return apiPost<BackgroundJob>(path(slug, code), {});
}

export function runBackgroundJob(slug: string, code: string): Promise<ApiResult<RunOutcome>> {
  return apiPost<RunOutcome>(path(slug, code, "/run"), {});
}

export function cancelBackgroundJob(slug: string, code: string): Promise<ApiResult<{ cancelled: boolean }>> {
  return apiPost<{ cancelled: boolean }>(path(slug, code, "/cancel"), {});
}
