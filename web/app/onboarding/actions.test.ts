import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  saveOnboardingDraft: vi.fn(),
  cancelOnboardingDraft: vi.fn(),
}));

vi.mock("./draft-api", () => api);

import { cancelOnboardingDraftAction, saveOnboardingDraftAction } from "./actions";
import { DRAFT_CONFLICT, DRAFT_FORBIDDEN } from "../../lib/onboarding";

describe("saveOnboardingDraftAction (T-K01)", () => {
  beforeEach(() => {
    api.saveOnboardingDraft.mockReset();
    api.cancelOnboardingDraft.mockReset();
  });

  it("refuses a missing name before calling the API", async () => {
    const result = await saveOnboardingDraftAction({ slug: "demo", name: "  ", description: "", version: 0 });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.fields.name).toBeTruthy();
    expect(api.saveOnboardingDraft).not.toHaveBeenCalled();
  });

  it("maps a version conflict to the fixed reload message", async () => {
    api.saveOnboardingDraft.mockResolvedValue({ ok: false, kind: "conflict" });
    const result = await saveOnboardingDraftAction({ slug: "demo", name: "Demo", description: "", version: 0 });
    expect(result).toEqual({ ok: false, message: DRAFT_CONFLICT, fields: {} });
  });

  it("maps a forbidden answer to the role refusal", async () => {
    api.saveOnboardingDraft.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await saveOnboardingDraftAction({ slug: "demo", name: "Demo", description: "", version: 0 });
    expect(result).toEqual({ ok: false, message: DRAFT_FORBIDDEN, fields: {} });
  });
});

describe("cancelOnboardingDraftAction (T-K01)", () => {
  it("maps a forbidden cancel to the role refusal", async () => {
    api.cancelOnboardingDraft.mockResolvedValue({ ok: false, kind: "forbidden" });
    const result = await cancelOnboardingDraftAction({ slug: "demo" });
    expect(result).toEqual({ ok: false, message: DRAFT_FORBIDDEN, fields: {} });
  });
});
