"use server";

// MCP token rotation (I03) server action. Server-only. Flag token_rotation: checked here as well as on the API.
// The current token is sent once to the API and is never returned. The new token is returned to the page once, for the
// operator to copy; this action keeps no copy of it, and it never logs it.
import type { ApiFailure } from "@/lib/api/client";
import { rotateMcpToken } from "@/lib/api/token-rotation";
import { explainFailure, fail, type ManageResult } from "@/lib/actions/result";
import { featureEnabled } from "@/lib/features";

const UNAVAILABLE = "Token rotation is not available.";
const REFUSED = "The current token was refused, or your role does not allow rotation. Check the token and try again.";

export type RotateResult =
  | { ok: true; newToken: string; oldSessionsRefused: boolean }
  | Extract<ManageResult, { ok: false }>;

function rotationFailure(failure: ApiFailure): Extract<ManageResult, { ok: false }> {
  // The API answers 403 both for a caller who is not a platform administrator and for a refused current token.
  if (failure.kind === "forbidden") return fail(REFUSED);
  if (failure.kind === "invalid") return fail("The token input was not accepted. Check it and try again.");
  return explainFailure(failure, "rotating the MCP token") as Extract<ManageResult, { ok: false }>;
}

export async function rotateMcpTokenAction(input: { current: string }): Promise<RotateResult> {
  if (!(await featureEnabled("token_rotation"))) return fail(UNAVAILABLE);
  const current = input.current.trim();
  if (current === "") return fail("Enter the current token.", { current: "Enter the current token." });
  const result = await rotateMcpToken(current);
  if (!result.ok) return rotationFailure(result);
  return {
    ok: true,
    newToken: result.data.new_token,
    oldSessionsRefused: result.data.old_agent_sessions_refused,
  };
}
