// Plan review rules for the screens (G04). These only decide what a page offers and how it reads. The API checks the
// role, the requester, the approval binding and the expiry on every call, and refuses what these helpers hide.
import type { PlanCounts, PlanOut, PlanState, RunOut, RunState } from "./api/plan-review";

export const PLAN_NOT_CONNECTED = "Plan review is not connected yet. A plan appears here once the approval step is available.";
export const PLAN_NONE = "No plan has been made for this request yet.";
export const SIMULATED_BANNER =
  "Simulated: no Terraform plan or apply ran against any account. Results come from the fake protected workflow.";
export const PLAN_UNAVAILABLE = "The plan could not be loaded. Try again in a moment.";
export const DECISION_UNAVAILABLE = "The decision could not be recorded. Try again in a moment.";
export const RUN_UNAVAILABLE = "The run could not be loaded. Try again in a moment.";
export const RETRY_UNAVAILABLE = "The retry could not be started. Try again in a moment.";
export const REASON_REQUIRED = "Give a reason for rejecting this plan.";
export const REASON_MAX = 500;

// Approver and admin decide. A requester never approves or rejects their own request (T-G02: requester self-approval).
export function canDecidePlan(input: { role: string | null | undefined; login: string; plan: PlanOut }): boolean {
  if (input.plan.state !== "awaiting_approval") return false;
  if (input.role !== "approver" && input.role !== "admin") return false;
  return input.login !== input.plan.requested_by;
}

// A retry is offered only for a finished, failed run. The API decides whether the attempt is still allowed.
export function canRetryRun(input: { role: string | null | undefined; run: RunOut }): boolean {
  if (input.run.state !== "failed" && input.run.state !== "partially_failed") return false;
  return input.role === "approver" || input.role === "admin" || input.role === "requester";
}

export function reasonError(reason: string): string | null {
  const text = reason.trim();
  if (text === "") return REASON_REQUIRED;
  if (text.length > REASON_MAX) return `Keep the reason to ${REASON_MAX} characters or fewer.`;
  return null;
}

export function countsSummary(counts: PlanCounts): string {
  return `${counts.create} to create, ${counts.update} to change, ${counts.replace} to replace, ${counts.destroy} to destroy`;
}

const PLAN_LABELS: Record<PlanState, string> = {
  awaiting_approval: "Waiting for approval",
  approved: "Approved",
  rejected: "Rejected",
  stale: "Stale",
  expired: "Expired",
};

export function planStateLabel(state: PlanState): string {
  return PLAN_LABELS[state];
}

const RUN_LABELS: Record<RunState, string> = {
  queued: "Queued",
  running: "Running",
  succeeded: "Succeeded",
  failed: "Failed",
  partially_failed: "Partly failed",
};

export function runStateLabel(state: RunState): string {
  return RUN_LABELS[state];
}

// Partial failure: the run stopped partway. The page says so and asks for a reading of the summary before any retry.
export function runNote(run: RunOut): string | null {
  if (run.state === "partially_failed") {
    return "The run stopped partway. Read the summary before you retry. A retry never repeats the whole run blindly.";
  }
  if (run.state === "failed") return "The run failed before it changed anything. Read the summary before you retry.";
  return null;
}

// What the page shows about a plan that is no longer current. Stale and expired plans need a new plan and approval.
export function planNote(plan: PlanOut): string | null {
  if (plan.state === "stale") {
    return plan.stale_reason
      ? `This plan is stale: ${plan.stale_reason}. Make a new plan and approval before anything runs.`
      : "This plan is stale. Make a new plan and approval before anything runs.";
  }
  if (plan.state === "expired") return "This approval expired. Make a new plan and approval before anything runs.";
  if (plan.state === "rejected" && plan.rejection_reason) return `Rejected: ${plan.rejection_reason}`;
  return null;
}
