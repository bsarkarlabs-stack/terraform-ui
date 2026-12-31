import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ disconnectOnboardingConnection: vi.fn() }));
vi.mock("../../lib/api/onboarding-connections", () => api);

import { disconnectConnectionAction } from "./actions";

describe("disconnectConnectionAction (K05)", () => {
  beforeEach(() => api.disconnectOnboardingConnection.mockReset());

  it("refuses an empty label before calling the API", async () => {
    const result = await disconnectConnectionAction({ slug: "demo", kind: "git", label: " " });
    expect(result.ok).toBe(false);
    expect(api.disconnectOnboardingConnection).not.toHaveBeenCalled();
  });

  it("reports the removed reference on success", async () => {
    api.disconnectOnboardingConnection.mockResolvedValue({ ok: true, data: undefined });
    const result = await disconnectConnectionAction({ slug: "demo", kind: "git", label: "app-repo" });
    expect(api.disconnectOnboardingConnection).toHaveBeenCalledWith("demo", "git", "app-repo");
    expect(result).toEqual({ ok: true, message: "Removed app-repo. It is no longer saved for this project." });
  });

  it("maps a forbidden answer to the admin-only message", async () => {
    api.disconnectOnboardingConnection.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await disconnectConnectionAction({ slug: "demo", kind: "git", label: "app-repo" });
    expect(result).toEqual({ ok: false, message: "Only a project admin can remove a connection reference." });
  });

  it("maps a missing reference to a reload message", async () => {
    api.disconnectOnboardingConnection.mockResolvedValue({ ok: false, kind: "not_found" });
    const result = await disconnectConnectionAction({ slug: "demo", kind: "git", label: "app-repo" });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.message).toMatch(/no longer saved/);
  });

  it("maps a dropped connection to the fixed retry message, not the API text", async () => {
    api.disconnectOnboardingConnection.mockResolvedValue({ ok: false, kind: "unavailable" });
    const result = await disconnectConnectionAction({ slug: "demo", kind: "git", label: "app-repo" });
    expect(result).toEqual({ ok: false, message: "The reference could not be removed. Try again in a moment." });
  });
});
