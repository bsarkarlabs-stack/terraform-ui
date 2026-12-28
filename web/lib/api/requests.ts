// Change requests (C1-2). Server-only. The Idempotency-Key is created by the caller per submit attempt (C4-1).
import { apiGet, apiPost, segment, type ApiResult } from "./client";
import type { CreateRequestIn, RequestDetailOut, RequestOut } from "./types";

export function listRequests(slug: string): Promise<ApiResult<RequestOut[]>> {
  return apiGet<RequestOut[]>(`/api/v1/projects/${segment(slug)}/requests`);
}

export function getRequest(slug: string, code: string): Promise<ApiResult<RequestDetailOut>> {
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
