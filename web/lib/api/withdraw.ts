// Withdraw a change request (D-043). Server-only. The route is POST /api/v1/projects/{slug}/requests/{code}/withdraw.
import { apiPost, segment, type ApiResult } from "./client";

export type WithdrawOut = { code: string; state: string };

export function withdrawRequest(slug: string, code: string, reason: string): Promise<ApiResult<WithdrawOut>> {
  return apiPost<WithdrawOut>(`/api/v1/projects/${segment(slug)}/requests/${segment(code)}/withdraw`, { reason });
}
