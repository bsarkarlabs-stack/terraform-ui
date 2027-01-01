import { describe, expect, it } from "vitest";
import type { PlanOut } from "./api/plan-review";
import {
  canDecidePlan,
  countsSummary,
  eventLabel,
  holdNote,
  operationLabel,
  planNote,
  planStateLabel,
  reasonError,
  REASON_MAX,
  REASON_REQUIRED,
  SIMULATED_BANNER,
  summaryText,
} from "./plan-review";

const plan: PlanOut = {
  id: "plan-1",
  state: "awaiting_approval",
  target_key: "dev-ap-south",
  source_commit: "0123456789abcdef0123456789abcdef01234567",
  workflow_ref: "refs/heads/main",
  counts: { create: 1, update: 0, replace: 0, destroy: 0 },
  requested_by: "requester.one",
  approved_by: null,
  rejected_by: null,
  rejection_reason: null,
  stale_reason: null,
  expires_at: "2027-01-01T00:00:00Z",
  simulated: true,
  operation_id: null,
};

describe("plan decision rules (G04, T-G02)", () => {
  it("lets an approver decide a plan that is waiting", () => {
    expect(canDecidePlan({ role: "approver", login: "approver.one", plan })).toBe(true);
    expect(canDecidePlan({ role: "admin", login: "admin.one", plan })).toBe(true);
  });

  it("never lets the requester decide their own plan (self-approval)", () => {
    expect(canDecidePlan({ role: "approver", login: "requester.one", plan })).toBe(false);
    expect(canDecidePlan({ role: "admin", login: "requester.one", plan })).toBe(false);
  });

  it("hides the decision from viewers, requesters and auditors", () => {
    for (const role of ["viewer", "requester", "auditor", null, undefined]) {
      expect(canDecidePlan({ role, login: "someone", plan })).toBe(false);
    }
  });

  it("offers no decision once the plan is no longer waiting", () => {
    for (const state of ["approved", "rejected", "stale", "expired"] as const) {
      expect(canDecidePlan({ role: "approver", login: "approver.one", plan: { ...plan, state } })).toBe(false);
    }
  });
});

describe("rejection reason (G04)", () => {
  it("refuses an empty or blank reason", () => {
    expect(reasonError("")).toBe(REASON_REQUIRED);
    expect(reasonError("   ")).toBe(REASON_REQUIRED);
  });

  it("refuses a reason over the limit and accepts one at the limit", () => {
    expect(reasonError("x".repeat(REASON_MAX + 1))).toMatch(/500/);
    expect(reasonError("x".repeat(REASON_MAX))).toBeNull();
  });
});

describe("hold after partial failure (G03, T-G03)", () => {
  it("says the state is held and that nothing is retried, for a partial failure or a held state", () => {
    for (const status of ["failed_partial", "held"]) {
      const note = holdNote(status);
      expect(note).toMatch(/held after a partial failure/);
      expect(note).toMatch(/Nothing is retried/);
      expect(note).toMatch(/new corrective plan and a new approval/);
    }
  });

  it("shows no hold note for any other status", () => {
    for (const status of ["submitted", "queued", "dispatched", "succeeded", "refused", "unknown"]) {
      expect(holdNote(status)).toBeNull();
    }
  });

  it("labels the G03 statuses and events in words, and shows an unknown one as it is", () => {
    expect(operationLabel("failed_partial")).toBe("Partial failure, state held");
    expect(operationLabel("something_new")).toBe("something_new");
    expect(eventLabel("callback_refused")).toBe("Callback refused");
    expect(eventLabel("something_new")).toBe("something_new");
  });

  it("writes the summary counts in fixed order and shows a dash when there are none", () => {
    expect(summaryText({ changed: 1, failed: 1 })).toBe("changed 1, failed 1");
    expect(summaryText(null)).toBe("-");
    expect(summaryText({})).toBe("-");
  });
});

describe("plan text", () => {
  it("shows the counts for create, change, replace and destroy", () => {
    expect(countsSummary({ create: 2, update: 1, replace: 0, destroy: 3 })).toBe(
      "2 to create, 1 to change, 0 to replace, 3 to destroy",
    );
  });

  it("names the stale reason and the rejection reason", () => {
    expect(planNote({ ...plan, state: "stale", stale_reason: "the source commit changed" })).toMatch(
      /stale: the source commit changed/,
    );
    expect(planNote({ ...plan, state: "rejected", rejection_reason: "wrong account" })).toBe("Rejected: wrong account");
    expect(planNote(plan)).toBeNull();
  });

  it("has a label for every plan state", () => {
    expect(planStateLabel("awaiting_approval")).toBe("Waiting for approval");
    expect(planStateLabel("expired")).toBe("Expired");
  });

  it("keeps the simulated banner explicit about no plan or apply running", () => {
    expect(SIMULATED_BANNER).toMatch(/no Terraform plan or apply ran/);
  });
});

describe("stale reasons (G04)", () => {
  it("turns each fixed stale code into a plain sentence", async () => {
    const { staleReasonText } = await import("./plan-review");
    expect(staleReasonText("source_changed")).toBe("the source commit changed");
    expect(staleReasonText("inputs_changed")).toBe("the request inputs changed");
    expect(staleReasonText("policy_changed")).toBe("the plan rules changed since the plan was made");
    expect(staleReasonText("superseded")).toBe("a newer plan has been made");
  });

  it("shows any other text as it is", async () => {
    const { staleReasonText } = await import("./plan-review");
    expect(staleReasonText("the branch moved")).toBe("the branch moved");
  });
});
