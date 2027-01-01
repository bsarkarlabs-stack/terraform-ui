// MCP token rotation (I03): the platform administrator gives the current token and receives the new one once. Server-only.
// Flag token_rotation. The API checks the platform administrator role and the current token on every call.
import { apiPost, type ApiResult } from "./client";

export type RotatedToken = { new_token: string; old_agent_sessions_refused: boolean };

export function rotateMcpToken(current: string): Promise<ApiResult<RotatedToken>> {
  return apiPost<RotatedToken>("/api/v1/platform/mcp-token/rotate", { current });
}
