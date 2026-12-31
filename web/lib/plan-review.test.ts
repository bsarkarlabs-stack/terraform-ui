import { describe, expect, it } from "vitest";
import type { PlanOut, RunOut } from "./api/plan-review";
import {
  canDecidePlan,
  canRetryRun,
  countsSummary,
  planNote,
  planStateLabel,
  reasonError,
  REASON_MAX,
  REASON_REQUIRED,
  runNote,
  runStateLabel,
  SIMULATED_BANNER,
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
  run_id: null,
};

const run: RunOut = {
  id: "run-1",
  state: "failed",
  plan_id: "plan-1",
  target_key: "dev-ap-south",
  attempt: 1,
  started_at: "2026-12-31T10:00:00Z",
  finished_at: "2026-12-31T10:01:00Z",
  summary: "Simulated failure",
  simulated: true,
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

describe("retry rules (G04, T-G03)", () => {
  it("offers a retry only for a failed or partly failed run, to an approver, admin or requester", () => {
    expect(canRetryRun({ role: "approver", run })).toBe(true);
    expect(canRetryRun({ role: "requester", run: { ...run, state: "partially_failed" } })).toBe(true);
    expect(canRetryRun({ role: "viewer", run })).toBe(false);
    expect(canRetryRun({ role: "approver", run: { ...run, state: "succeeded" } })).toBe(false);
    expect(canRetryRun({ role: "approver", run: { ...run, state: "running" } })).toBe(false);
  });

  it("never describes a partial failure as a blind retry", () => {
    const note = runNote({ ...run, state: "partially_failed" });
    expect(note).toMatch(/stopped partway/);
    expect(note).toMatch(/never repeats the whole run blindly/);
    expect(runNote({ ...run, state: "succeeded" })).toBeNull();
  });
});

describe("plan and run text", () => {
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

  it("has a label for every plan and run state", () => {
    expect(planStateLabel("awaiting_approval")).toBe("Waiting for approval");
    expect(runStateLabel("partially_failed")).toBe("Partly failed");
  });

  it("keeps the simulated banner explicit about no plan or apply running", () => {
    expect(SIMULATED_BANNER).toMatch(/no Terraform plan or apply ran/);
  });
});
