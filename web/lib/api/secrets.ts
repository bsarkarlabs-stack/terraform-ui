// Write-only secret input (I03-A). Server-only. The API returns a fingerprint and never the value.
import { apiGet, apiPost, segment, type ApiResult } from "./client";

export type SecretWriteOut = { fingerprint: string };
export type SecretRefOut = { name: string; fingerprint: string };

export function listSecrets(slug: string): Promise<ApiResult<SecretRefOut[]>> {
  return apiGet<SecretRefOut[]>(`/api/v1/projects/${segment(slug)}/secrets`);
}

export function writeSecret(slug: string, body: { reference: string; value: string }): Promise<ApiResult<SecretWriteOut>> {
  return apiPost<SecretWriteOut>(`/api/v1/projects/${segment(slug)}/secrets`, body);
}
