// Subnet VPC lookup and validation, inside one project (C9-1). Server-only. The API checks the rules and the
// target's visibility; this file only calls it.
import { apiGet, apiPost, segment, type ApiFailure, type ApiResult } from "./client";
import type { RequestOut } from "./types";

export type SubnetFacts = { name: string; cidr: string };

export type VpcOut = {
  id: string;
  name: string;
  cidr: string;
  azs: string[];
  route_tables: string[];
  subnets: SubnetFacts[];
};

export type SubnetValidateIn = {
  target_key: string;
  vpc_id: string;
  subnet_name: string;
  cidr: string;
  az: string;
  route_table_id: string;
};

export type SubnetValidateOut = { valid: boolean; errors: Record<string, string> };

export function listVpcs(slug: string, targetKey: string): Promise<ApiResult<VpcOut[]>> {
  return apiGet<VpcOut[]>(`/api/v1/projects/${segment(slug)}/targets/${segment(targetKey)}/vpcs`);
}

// The API answers 400 with {valid: false, errors: {field: message}} when the subnet fails validation. That is an answer,
// not a failure: the client maps it to valid=false with the field messages. Any other failure stays a failure.
export function validationFromFailure(failure: ApiFailure): SubnetValidateOut | null {
  if (failure.kind !== "invalid" || !failure.fields) return null;
  return { valid: false, errors: failure.fields };
}

export async function validateSubnetRequest(slug: string, body: SubnetValidateIn): Promise<ApiResult<SubnetValidateOut>> {
  const result = await apiPost<SubnetValidateOut>(`/api/v1/projects/${segment(slug)}/subnets/validate`, body);
  if (result.ok) return result;
  const refused = validationFromFailure(result);
  return refused ? { ok: true, data: refused } : result;
}

// Validates again and creates the request, through the same request service as POST /requests.
export function createSubnetRequest(
  slug: string,
  body: SubnetValidateIn & { summary: string },
  idempotencyKey: string,
): Promise<ApiResult<RequestOut>> {
  return apiPost<RequestOut>(`/api/v1/projects/${segment(slug)}/subnets/requests`, body, {
    "Idempotency-Key": idempotencyKey,
  });
}
