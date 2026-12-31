// Per-project MCP access and Cursor enrollment (migration 0031). Server-only. Flag cursor_context_panel.
// A project admin switches MCP on for one project, then creates single-use enrollment codes. Codes are shown once.
import { apiGet, apiPost, apiPut, segment, type ApiResult } from "./client";

export type McpAgentOut = {
  agent_name: string;
  status: string;
  last_heartbeat_at: string;
  expires_at: string;
  revoked_at: string | null;
};

export type McpAccessOut = {
  slug: string;
  enabled: boolean;
  agents: McpAgentOut[];
  unused_enrollment_codes: number;
};

// session_credential is created with the code and shown once. Cursor presents it in the x-sbe-agent-session header.
export type EnrollmentOut = { code: string; session_credential: string; expires_at: string };

export function getMcpAccess(slug: string): Promise<ApiResult<McpAccessOut>> {
  return apiGet<McpAccessOut>(`/api/v1/projects/${segment(slug)}/mcp-access`);
}

export function setMcpAccess(slug: string, enabled: boolean): Promise<ApiResult<McpAccessOut>> {
  return apiPut<McpAccessOut>(`/api/v1/projects/${segment(slug)}/mcp-access`, { enabled });
}

export function createEnrollment(slug: string): Promise<ApiResult<EnrollmentOut>> {
  return apiPost<EnrollmentOut>(`/api/v1/projects/${segment(slug)}/agent-enrollments`, {});
}

// Rotation ends every open session of one agent and returns a new code and credential, shown once (admin only).
export function rotateAgent(slug: string, agentName: string, reason: string): Promise<ApiResult<EnrollmentOut>> {
  return apiPost<EnrollmentOut>(
    `/api/v1/projects/${segment(slug)}/agents/${segment(agentName)}/rotate`,
    { reason },
  );
}
