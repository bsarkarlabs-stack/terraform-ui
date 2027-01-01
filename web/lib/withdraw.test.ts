import { describe, expect, it } from "vitest";
import { canWithdraw, WITHDRAW_REASON_MAX, withdrawReasonError, WITHDRAWABLE_STATES } from "./withdraw";

describe("canWithdraw (D-043)", () => {
  it("offers a withdrawal for the four states the API accepts", () => {
    expect([...WITHDRAWABLE_STATES].sort()).toEqual(["Claimed", "CodeReady", "NeedsCorrection", "Pending"]);
    for (const state of WITHDRAWABLE_STATES) expect(canWithdraw(state)).toBe(true);
  });

  it("does not offer a withdrawal once the request is past code or closed", () => {
    for (const state of ["Validated", "CodeCommitted", "Planning", "AwaitingApproval", "Applying", "Completed", "Failed", "Rejected"]) {
      expect(canWithdraw(state)).toBe(false);
    }
  });
});

describe("withdrawReasonError", () => {
  it("accepts an empty reason, since the reason is optional", () => {
    expect(withdrawReasonError("")).toBeNull();
  });

  it("accepts a reason at the limit and refuses one past it", () => {
    expect(withdrawReasonError("a".repeat(WITHDRAW_REASON_MAX))).toBeNull();
    expect(withdrawReasonError("a".repeat(WITHDRAW_REASON_MAX + 1))).not.toBeNull();
  });
});
