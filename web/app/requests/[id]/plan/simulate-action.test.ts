import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ simulateRequestPlan: vi.fn(), approveRequestPlan: vi.fn(), rejectRequestPlan: vi.fn() }));
const flags = vi.hoisted(() => ({ featureEnabled: vi.fn() }));

vi.mock("@/lib/api/plan-review", () => api);
vi.mock("@/lib/features", () => flags);

import { simulatePlanAction } from "./actions";
import { SIMULATE_DONE, SIMULATE_UNAVAILABLE } from "@/lib/plan-review";

beforeEach(() => {
  api.simulateRequestPlan.mockReset();
  flags.featureEnabled.mockReset();
  flags.featureEnabled.mockResolvedValue(true);
});

describe("simulatePlanAction (G04)", () => {
  it("does nothing when simulated_apply is off", async () => {
    flags.featureEnabled.mockResolvedValue(false);
    const result = await simulatePlanAction({ slug: "demo", code: "REQ-1" });
    expect(result).toEqual({ ok: false, message: SIMULATE_UNAVAILABLE });
    expect(api.simulateRequestPlan).not.toHaveBeenCalled();
  });

  it("reports a made plan as simulated and applies nothing", async () => {
    api.simulateRequestPlan.mockResolvedValue({ ok: true, data: {} });
    const result = await simulatePlanAction({ slug: "demo", code: "REQ-1" });
    expect(api.simulateRequestPlan).toHaveBeenCalledWith("demo", "REQ-1");
    expect(result).toEqual({ ok: true, message: SIMULATE_DONE });
  });

  it("shows a refused or failed run as not made, never as a rejection", async () => {
    api.simulateRequestPlan.mockResolvedValue({ ok: false, kind: "conflict" });
    const result = await simulatePlanAction({ slug: "demo", code: "REQ-1" });
    expect(result).toEqual({ ok: false, message: SIMULATE_UNAVAILABLE });
    expect(result.ok ? "" : result.message).not.toMatch(/^Plan rejected/);
  });

  it("uses the role message for a forbidden caller", async () => {
    api.simulateRequestPlan.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await simulatePlanAction({ slug: "demo", code: "REQ-1" });
    expect(result).toEqual({ ok: false, message: "Your role cannot decide this plan. Ask a project approver." });
  });
});
