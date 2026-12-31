"use server";

// Connect Cursor: switch MCP access on or off for one project, and create a single-use enrollment code.
// Server-only. Flag cursor_context_panel. The API decides every permission (project admin only).
import { createEnrollment, rotateAgent, setMcpAccess, type EnrollmentOut, type McpAccessOut } from "@/lib/api/mcp-access";
import { featureEnabled } from "@/lib/features";
import { explainFailure, fail, type ManageResult } from "@/lib/actions/result";

export type McpAccessResult = { ok: true; data: McpAccessOut } | Extract<ManageResult, { ok: false }>;
export type EnrollmentResult = { ok: true; data: EnrollmentOut } | Extract<ManageResult, { ok: false }>;

const UNAVAILABLE = "Connect Cursor is not available.";

export async function setMcpAccessAction(input: { slug: string; enabled: boolean }): Promise<McpAccessResult> {
  if (!(await featureEnabled("cursor_context_panel"))) return fail(UNAVAILABLE);
  const result = await setMcpAccess(input.slug, input.enabled);
  if (!result.ok) {
    if (result.kind === "not_found") return fail(UNAVAILABLE);
    return explainFailure(result, "changing Cursor access") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, data: result.data };
}

export async function rotateAgentAction(input: { slug: string; agentName: string }): Promise<EnrollmentResult> {
  if (!(await featureEnabled("cursor_context_panel"))) return fail(UNAVAILABLE);
  const name = input.agentName.trim();
  if (name === "" || name.length > 64) return fail("Choose a registered agent.");
  const result = await rotateAgent(input.slug, name, "rotated from the dashboard");
  if (!result.ok) {
    if (result.kind === "not_found") return fail(UNAVAILABLE);
    return explainFailure(result, "rotating this agent") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, data: result.data };
}

export async function createEnrollmentAction(input: { slug: string }): Promise<EnrollmentResult> {
  if (!(await featureEnabled("cursor_context_panel"))) return fail(UNAVAILABLE);
  const result = await createEnrollment(input.slug);
  if (!result.ok) {
    if (result.kind === "not_found") return fail(UNAVAILABLE);
    return explainFailure(result, "creating a Cursor code") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, data: result.data };
}
