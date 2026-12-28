// Audit, agents and connections (C1-2). Server-only.
import { apiGet, segment, type ApiResult } from "./client";
import type { AgentOut, AuditOut, ConnectionsOut } from "./types";
import { auditFilterParams, type AuditFilters } from "@/lib/audit-filters";

export type AuditOptions = AuditFilters & { offset?: number; limit?: number };

// Audit events of one project (C7-3). Readable by project admins and auditors (B.8).
export function listAudit(slug: string, options: AuditOptions = {}): Promise<ApiResult<AuditOut[]>> {
  const params = auditFilterParams(options);
  if (options.offset !== undefined) params.set("offset", String(options.offset));
  if (options.limit !== undefined) params.set("limit", String(options.limit));
  const query = params.toString();
  return apiGet<AuditOut[]>(`/api/v1/projects/${segment(slug)}/audit${query ? `?${query}` : ""}`);
}

export function listAgents(slug: string): Promise<ApiResult<AgentOut[]>> {
  return apiGet<AgentOut[]>(`/api/v1/projects/${segment(slug)}/agents`);
}

export function getConnections(slug: string): Promise<ApiResult<ConnectionsOut>> {
  return apiGet<ConnectionsOut>(`/api/v1/projects/${segment(slug)}/connections`);
}
