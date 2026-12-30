// K03 connection references and simulated tests. Server-only. Flag connection_tests.
import { apiGet, apiPost, segment, type ApiResult } from "./client";

export type ConnectionRefOut = { kind: string; label: string; reference: string };
export type ConnectionTestOut = { status: string; reason: string | null; checked_at: string | null };

export function listConnections(slug: string): Promise<ApiResult<ConnectionRefOut[]>> {
  return apiGet<ConnectionRefOut[]>(`/api/v1/projects/${segment(slug)}/connection-refs`);
}

export function saveConnection(
  slug: string,
  body: { kind: string; label: string; reference: string },
): Promise<ApiResult<ConnectionRefOut>> {
  return apiPost<ConnectionRefOut>(`/api/v1/projects/${segment(slug)}/connection-refs`, body);
}

export function testConnection(
  slug: string,
  body: { kind: string; label: string },
): Promise<ApiResult<ConnectionTestOut>> {
  return apiPost<ConnectionTestOut>(`/api/v1/projects/${segment(slug)}/connection-refs/test`, body);
}

export function retryConnection(
  slug: string,
  body: { kind: string; label: string },
): Promise<ApiResult<ConnectionTestOut>> {
  return apiPost<ConnectionTestOut>(`/api/v1/projects/${segment(slug)}/connection-refs/retry`, body);
}
