import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  approveRequestPlan: vi.fn(),
  rejectRequestPlan: vi.fn(),
}));

vi.mock("@/lib/api/plan-review", () => api);

import { approvePlanAction, rejectPlanAction } from "./actions";

const KEY = "key-12345678";

describe("approvePlanAction (G04, T-G02)", () => {
  beforeEach(() => {
    api.approveRequestPlan.mockReset();
  });

  it("refuses a malformed idempotency key before calling the API", async () => {
    const result = await approvePlanAction({ slug: "demo", code: "REQ-1", planId: "plan-1", idempotencyKey: "x" });
    expect(result.ok).toBe(false);
    expect(api.approveRequestPlan).not.toHaveBeenCalled();
  });

  it("maps a conflict to the stale-plan message and never shows the API text", async () => {
    api.approveRequestPlan.mockResolvedValue({ ok: false, kind: "conflict", detail: "approval binding mismatch" });
    const result = await approvePlanAction({ slug: "demo", code: "REQ-1", planId: "plan-1", idempotencyKey: KEY });
    expect(result).toEqual({ ok: false, message: "This plan changed or expired. Reload the page to see the current plan." });
  });

  it("maps a forbidden answer to the role message", async () => {
    api.approveRequestPlan.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await approvePlanAction({ slug: "demo", code: "REQ-1", planId: "plan-1", idempotencyKey: KEY });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.message).toMatch(/approver/);
  });

  it("maps a dropped connection to the fixed unavailable message", async () => {
    api.approveRequestPlan.mockResolvedValue({ ok: false, kind: "unavailable" });
    const result = await approvePlanAction({ slug: "demo", code: "REQ-1", planId: "plan-1", idempotencyKey: KEY });
    expect(result).toEqual({ ok: false, message: "The decision could not be recorded. Try again in a moment." });
  });

  it("passes the plan id and the key through on success", async () => {
    api.approveRequestPlan.mockResolvedValue({ ok: true, data: {} });
    const result = await approvePlanAction({ slug: "demo", code: "REQ-1", planId: "plan-1", idempotencyKey: KEY });
    expect(result.ok).toBe(true);
    expect(api.approveRequestPlan).toHaveBeenCalledWith("demo", "REQ-1", "plan-1", KEY);
  });
});

describe("rejectPlanAction (G04)", () => {
  beforeEach(() => {
    api.rejectRequestPlan.mockReset();
  });

  it("refuses an empty reason before calling the API", async () => {
    const result = await rejectPlanAction({ slug: "demo", code: "REQ-1", planId: "plan-1", reason: "  " });
    expect(result.ok).toBe(false);
    expect(api.rejectRequestPlan).not.toHaveBeenCalled();
  });

  it("sends the trimmed reason and reports success", async () => {
    api.rejectRequestPlan.mockResolvedValue({ ok: true, data: {} });
    const result = await rejectPlanAction({ slug: "demo", code: "REQ-1", planId: "plan-1", reason: " wrong account " });
    expect(result.ok).toBe(true);
    expect(api.rejectRequestPlan).toHaveBeenCalledWith("demo", "REQ-1", "plan-1", "wrong account");
  });
});
