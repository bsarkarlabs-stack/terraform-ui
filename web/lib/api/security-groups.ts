// Security-group form calls, inside one project (A02). Server-only. The API applies the rules.
import { apiGet, apiPost, segment, type ApiResult } from "./client";
import type { RequestOut } from "./types";

export type SecurityGroupIn = {
  target_key: string;
  vpc_id: string;
  group_name: string;
  direction: "ingress" | "egress";
  protocol: "tcp" | "udp" | "icmp" | "all";
  from_port: number | null;
  to_port: number | null;
  cidr: string | null;
  source_group_id: string | null;
  affected_consumers: string;
};

export function listSecurityGroups(slug: string, targetKey: string, vpcId: string): Promise<ApiResult<string[]>> {
  return apiGet<string[]>(`/api/v1/projects/${segment(slug)}/targets/${segment(targetKey)}/vpcs/${segment(vpcId)}/security-groups`);
}

export function validateSecurityGroup(
  slug: string,
  body: SecurityGroupIn,
): Promise<ApiResult<{ valid: boolean; errors: Record<string, string> }>> {
  return apiPost(`/api/v1/projects/${segment(slug)}/security-groups/validate`, body);
}

export function createSecurityGroupRequest(
  slug: string,
  body: SecurityGroupIn & { summary: string },
  idempotencyKey: string,
): Promise<ApiResult<RequestOut>> {
  return apiPost<RequestOut>(`/api/v1/projects/${segment(slug)}/security-groups/requests`, body, { "Idempotency-Key": idempotencyKey });
}
