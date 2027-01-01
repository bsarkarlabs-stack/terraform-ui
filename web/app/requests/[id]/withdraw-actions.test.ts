import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ withdrawRequest: vi.fn() }));
vi.mock("@/lib/api/withdraw", () => ({ withdrawRequest: mocks.withdrawRequest }));

import { withdrawRequestAction } from "./withdraw-actions";
import { WITHDRAW_REASON_MAX } from "@/lib/withdraw";

beforeEach(() => {
  mocks.withdrawRequest.mockReset();
});

describe("withdrawRequestAction", () => {
  it("refuses a reason over the limit without calling the API", async () => {
    const result = await withdrawRequestAction({ slug: "demo", code: "req-1", reason: "a".repeat(WITHDRAW_REASON_MAX + 1) });
    expect(result.ok).toBe(false);
    expect(mocks.withdrawRequest).not.toHaveBeenCalled();
  });

  it("sends the trimmed reason and reports success", async () => {
    mocks.withdrawRequest.mockResolvedValue({ ok: true, data: { code: "req-1", state: "Rejected" } });
    const result = await withdrawRequestAction({ slug: "demo", code: "req-1", reason: "  no longer needed  " });
    expect(mocks.withdrawRequest).toHaveBeenCalledWith("demo", "req-1", "no longer needed");
    expect(result).toEqual({ ok: true, message: expect.stringContaining("Request withdrawn") });
  });

  it("shows fixed text for a forbidden caller, never the API's own message", async () => {
    mocks.withdrawRequest.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await withdrawRequestAction({ slug: "demo", code: "req-1", reason: "" });
    expect(result).toEqual({
      ok: false,
      message: "Only the request creator or a project admin can withdraw this request.",
    });
  });

  it("tells the user a request past its state can no longer be withdrawn on a conflict", async () => {
    mocks.withdrawRequest.mockResolvedValue({ ok: false, kind: "conflict", detail: "A Validated request cannot be withdrawn." });
    const result = await withdrawRequestAction({ slug: "demo", code: "req-1", reason: "" });
    expect(result.ok).toBe(false);
    expect(result.message).toContain("can no longer be withdrawn");
    expect(result.message).not.toContain("Validated");
  });
});
