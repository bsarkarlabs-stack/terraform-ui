import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  apiGet: vi.fn(),
  apiPost: vi.fn(),
}));

// The real segment() stays in place, so an unsafe path segment is still refused before any call.
vi.mock("./client", async (importOriginal) => ({ ...(await importOriginal<typeof import("./client")>()), ...api }));

import { approveRequestPlan, getRequestPlan, getRequestRun, rejectRequestPlan, retryRequestRun } from "./plan-review";

describe("plan review client (G04, PROVISIONAL routes for G02 and G03)", () => {
  beforeEach(() => {
    api.apiGet.mockReset();
    api.apiPost.mockReset();
  });

  it("reads the saved plan of a request", async () => {
    api.apiGet.mockResolvedValue({ ok: false, kind: "not_found" });
    const result = await getRequestPlan("demo", "REQ-1");
    expect(api.apiGet).toHaveBeenCalledWith("/api/v1/projects/demo/requests/REQ-1/plan");
    expect(result).toEqual({ ok: false, kind: "not_found" });
  });

  it("sends the approval with its Idempotency-Key and the plan id only", async () => {
    api.apiPost.mockResolvedValue({ ok: false, kind: "unavailable" });
    await approveRequestPlan("demo", "REQ-1", "plan-1", "key-12345678");
    expect(api.apiPost).toHaveBeenCalledWith(
      "/api/v1/projects/demo/requests/REQ-1/plan/approve",
      { plan_id: "plan-1" },
      { "Idempotency-Key": "key-12345678" },
    );
  });

  it("sends the rejection reason with the plan id", async () => {
    api.apiPost.mockResolvedValue({ ok: false, kind: "unavailable" });
    await rejectRequestPlan("demo", "REQ-1", "plan-1", "wrong account");
    expect(api.apiPost).toHaveBeenCalledWith("/api/v1/projects/demo/requests/REQ-1/plan/reject", {
      plan_id: "plan-1",
      reason: "wrong account",
    });
  });

  it("reads a run and retries it with an Idempotency-Key", async () => {
    api.apiGet.mockResolvedValue({ ok: false, kind: "not_found" });
    api.apiPost.mockResolvedValue({ ok: false, kind: "conflict" });
    await getRequestRun("demo", "REQ-1", "run-1");
    await retryRequestRun("demo", "REQ-1", "run-1", "key-12345678");
    expect(api.apiGet).toHaveBeenCalledWith("/api/v1/projects/demo/requests/REQ-1/runs/run-1");
    expect(api.apiPost).toHaveBeenCalledWith(
      "/api/v1/projects/demo/requests/REQ-1/runs/run-1/retry",
      {},
      { "Idempotency-Key": "key-12345678" },
    );
  });

  it("makes no call for an unsafe path segment and reports not found", async () => {
    const result = await getRequestPlan("demo", "../other");
    expect(result).toEqual({ ok: false, kind: "not_found" });
    expect(api.apiGet).not.toHaveBeenCalled();
  });
});
