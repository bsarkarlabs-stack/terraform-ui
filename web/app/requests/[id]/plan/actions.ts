"use server";

// Plan approve and reject (G04). Server-only: the browser sends the ids and the reason here. The API checks the role,
// the requester, the approval binding and the expiry. Failures show fixed text, never the API's own message.
import { approveRequestPlan, rejectRequestPlan } from "@/lib/api/plan-review";
import { DECISION_UNAVAILABLE, reasonError } from "@/lib/plan-review";

export type PlanDecisionResult = { ok: true; message: string } | { ok: false; message: string };

const KEY_PATTERN = /^[A-Za-z0-9-]{8,64}$/;

const SIGN_IN = "Sign in to make this change.";
const FORBIDDEN = "Your role cannot decide this plan. Ask a project approver.";
const STALE = "This plan changed or expired. Reload the page to see the current plan.";
const NOT_FOUND = "This request is not available to you.";

function failureText(kind: string): string {
  if (kind === "unauthorized") return SIGN_IN;
  if (kind === "forbidden") return FORBIDDEN;
  if (kind === "not_found") return NOT_FOUND;
  if (kind === "conflict") return STALE;
  return DECISION_UNAVAILABLE;
}

export async function approvePlanAction(input: {
  slug: string;
  code: string;
  planId: string;
  idempotencyKey: string;
}): Promise<PlanDecisionResult> {
  if (!KEY_PATTERN.test(input.idempotencyKey) || input.planId.trim() === "") {
    return { ok: false, message: "The form could not be sent. Reload the page and try again." };
  }
  const result = await approveRequestPlan(input.slug, input.code, input.planId, input.idempotencyKey);
  if (!result.ok) return { ok: false, message: failureText(result.kind) };
  return { ok: true, message: "Plan approved. The run status appears on the request once it starts." };
}

export async function rejectPlanAction(input: {
  slug: string;
  code: string;
  planId: string;
  reason: string;
}): Promise<PlanDecisionResult> {
  const problem = reasonError(input.reason);
  if (problem) return { ok: false, message: problem };
  if (input.planId.trim() === "") {
    return { ok: false, message: "The form could not be sent. Reload the page and try again." };
  }
  const result = await rejectRequestPlan(input.slug, input.code, input.planId, input.reason.trim());
  if (!result.ok) return { ok: false, message: failureText(result.kind) };
  return { ok: true, message: "Plan rejected. The request stays as it is until a new plan is made." };
}
