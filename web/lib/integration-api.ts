// Live checks for the Integrations page. Server-side only. No token is sent: the check only proves that the
// MCP endpoint exists and asks for a token (it answers 401 without one). It never reads the token itself.
import { API_BASE } from "./catalog-api";

export type McpCheck =
  | { ok: true; status: number; tokenRequired: boolean }
  | { ok: false; status: number | null };

export async function checkMcpEndpoint(): Promise<McpCheck> {
  try {
    const response = await fetch(`${API_BASE}/mcp/`, {
      method: "POST",
      cache: "no-store",
      headers: { "content-type": "application/json" },
      body: "{}",
    });
    return { ok: true, status: response.status, tokenRequired: response.status === 401 };
  } catch {
    return { ok: false, status: null };
  }
}
