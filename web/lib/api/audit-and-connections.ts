// Audit, agents and connections (C1-2). Server-only.
import { apiGet, segment, type ApiResult } from "./client";
import type { AgentOut, AuditOut, ConnectionsOut } from "./types";

export function listAudit(slug: string): Promise<ApiResult<AuditOut[]>> {
  return apiGet<AuditOut[]>(`/api/v1/projects/${segment(slug)}/audit`);
}

export function listAgents(slug: string): Promise<ApiResult<AgentOut[]>> {
  return apiGet<AgentOut[]>(`/api/v1/projects/${segment(slug)}/agents`);
}

export function getConnections(slug: string): Promise<ApiResult<ConnectionsOut>> {
  return apiGet<ConnectionsOut>(`/api/v1/projects/${segment(slug)}/connections`);
}
