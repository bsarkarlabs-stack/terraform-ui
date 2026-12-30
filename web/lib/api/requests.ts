// Change requests (C1-2). Server-only. The Idempotency-Key is created by the caller per submit attempt (C4-1).
import { apiGet, apiPost, segment, type ApiResult } from "./client";
import type { CreateRequestIn, RequestDetailOut, RequestDiffOut, RequestOut } from "./types";

export type RequestListOptions = { state?: string; offset?: number; limit?: number };

export function listRequests(slug: string, options: RequestListOptions = {}): Promise<ApiResult<RequestOut[]>> {
  const params = new URLSearchParams();
  if (options.state) params.set("state", options.state);
  if (options.offset !== undefined) params.set("offset", String(options.offset));
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  const query = params.toString();
  return apiGet<RequestOut[]>(`/api/v1/projects/${segment(slug)}/requests${query ? `?${query}` : ""}`);
}

// A code from the URL that cannot be a path segment names no request: not found, with no call.
function isSegment(value: string): boolean {
  try {
    segment(value);
    return true;
  } catch {
    return false;
  }
}

export function getRequestDiff(slug: string, code: string): Promise<ApiResult<RequestDiffOut>> {
  if (!isSegment(code)) return Promise.resolve({ ok: false, kind: "not_found" });
  return apiGet<RequestDiffOut>(`/api/v1/projects/${segment(slug)}/requests/${segment(code)}/diff`);
}

export function getRequest(slug: string, code: string): Promise<ApiResult<RequestDetailOut>> {
  if (!isSegment(code)) return Promise.resolve({ ok: false, kind: "not_found" });
  return apiGet<RequestDetailOut>(`/api/v1/projects/${segment(slug)}/requests/${segment(code)}`);
}

export function createRequest(
  slug: string,
  body: CreateRequestIn,
  idempotencyKey: string,
): Promise<ApiResult<RequestOut>> {
  return apiPost<RequestOut>(`/api/v1/projects/${segment(slug)}/requests`, body, {
    "Idempotency-Key": idempotencyKey,
  });
}
