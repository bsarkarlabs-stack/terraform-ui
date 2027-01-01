// Plan review rules for the screens (G04). These only decide what a page offers and how it reads. The API checks the
// role, the requester, the approval binding and the expiry on every call, and refuses what these helpers hide.
import type { PlanCounts, PlanOut, PlanState } from "./api/plan-review";

export const PLAN_NOT_CONNECTED = "Plan review is not connected yet. A plan appears here once the approval step is available.";
export const PLAN_NONE = "No plan has been made for this request yet.";
export const SIMULATED_BANNER =
  "Simulated: no Terraform plan or apply ran against any account. Results come from the fake protected workflow.";
export const PLAN_UNAVAILABLE = "The plan could not be loaded. Try again in a moment.";
export const DECISION_UNAVAILABLE = "The decision could not be recorded. Try again in a moment.";
export const TIMELINE_UNAVAILABLE = "The run could not be loaded. Try again in a moment.";
export const TIMELINE_NONE = "This run is not recorded for this request, or it has not started.";
export const REASON_REQUIRED = "Give a reason for rejecting this plan.";
export const REASON_MAX = 500;

// Approver and admin decide. A requester never approves or rejects their own request (T-G02: requester self-approval).
export function canDecidePlan(input: { role: string | null | undefined; login: string; plan: PlanOut }): boolean {
  if (input.plan.state !== "awaiting_approval") return false;
  if (input.role !== "approver" && input.role !== "admin") return false;
  return input.login !== input.plan.requested_by;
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

// G03 operation statuses (api/app/services/simulated_apply.py). An unknown status is shown as it is, never guessed.
const OPERATION_LABELS: Record<string, string> = {
  submitted: "Submitted",
  queued: "Queued behind an active run",
  dispatched: "Dispatched (simulated)",
  succeeded: "Succeeded",
  failed_partial: "Partial failure, state held",
  held: "State held",
  refused: "Refused before dispatch",
  unknown: "Unknown operation",
};

export function operationLabel(status: string): string {
  return OPERATION_LABELS[status] ?? status;
}

// G03 event names, shown in words. An unknown event shows its name.
const EVENT_LABELS: Record<string, string> = {
  queued: "Queued",
  dispatched: "Dispatched",
  callback_accepted: "Callback accepted",
  callback_refused: "Callback refused",
  completed: "Completed",
  partial_failure: "Partial failure",
  held: "State held",
  refused: "Refused",
};

export function eventLabel(event: string): string {
  return EVENT_LABELS[event] ?? event;
}

// A held state after a partial failure. G03 never retries it: release needs a new corrective plan and a new approval.
export function holdNote(status: string): string | null {
  if (status === "failed_partial" || status === "held") {
    return "The state is held after a partial failure. Nothing is retried. Releasing it needs a new corrective plan and a new approval.";
  }
  return null;
}

// The API answers fixed stale codes. Each has a plain sentence here. Any other text is shown as it is.
const STALE_REASON_TEXT: Record<string, string> = {
  superseded: "a newer plan has been made",
  source_changed: "the source commit changed",
  target_changed: "the target changed",
  state_changed: "the state identity changed",
  policy_changed: "the plan rules changed since the plan was made",
  inputs_changed: "the request inputs changed",
};

export function staleReasonText(reason: string): string {
  return STALE_REASON_TEXT[reason] ?? reason;
}

export const SIMULATE_DONE = "The simulated plan is ready for review. Nothing is applied.";
export const SIMULATE_UNAVAILABLE =
  "The simulated plan could not be made. Nothing was approved or rejected. Check that the request has a local commit and a stack state, then try again.";

// What the page shows about a plan that is no longer current. Stale and expired plans need a new plan and approval.
export function planNote(plan: PlanOut): string | null {
  if (plan.state === "stale") {
    return plan.stale_reason
      ? `This plan is stale: ${staleReasonText(plan.stale_reason)}. Make a new plan and approval before anything runs.`
      : "This plan is stale. Make a new plan and approval before anything runs.";
  }
  if (plan.state === "expired") return "This approval expired. Make a new plan and approval before anything runs.";
  if (plan.state === "rejected" && plan.rejection_reason) return `Rejected: ${plan.rejection_reason}`;
  return null;
}

export function summaryText(summary: Record<string, number> | null): string {
  if (!summary) return "-";
  const entries = Object.entries(summary);
  if (entries.length === 0) return "-";
  return entries.map(([key, value]) => `${key} ${value}`).join(", ");
}
