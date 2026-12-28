// Subnet VPC lookup and validation, inside one project (C9-1). Server-only. The API checks the rules and the
// target's visibility; this file only calls it.
import { apiGet, apiPost, segment, type ApiResult } from "./client";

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

export function validateSubnetRequest(slug: string, body: SubnetValidateIn): Promise<ApiResult<SubnetValidateOut>> {
  return apiPost<SubnetValidateOut>(`/api/v1/projects/${segment(slug)}/subnets/validate`, body);
}
