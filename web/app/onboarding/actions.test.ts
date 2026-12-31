import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  saveOnboardingDraft: vi.fn(),
  cancelOnboardingDraft: vi.fn(),
  getOnboardingDraft: vi.fn(),
}));

vi.mock("./draft-api", () => api);

import { cancelOnboardingDraftAction, reloadOnboardingDraftAction, saveOnboardingDraftAction } from "./actions";
import { DRAFT_CONFLICT, DRAFT_FORBIDDEN } from "../../lib/onboarding";
import { DRAFT_UNAVAILABLE } from "../../lib/onboarding-draft-state";
import { SIGN_IN_TEXT } from "../../lib/actions/result";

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

describe("reloadOnboardingDraftAction (T-K05 d)", () => {
  beforeEach(() => {
    api.getOnboardingDraft.mockReset();
  });

  it("returns the server draft on reconnect", async () => {
    const draft = { name: "Demo", description: "Notes", version: 2, updated_by: "admin" };
    api.getOnboardingDraft.mockResolvedValue({ ok: true, data: draft });
    expect(await reloadOnboardingDraftAction({ slug: "demo" })).toEqual({ ok: true, draft });
  });

  it("reports a removed read permission as forbidden, with the role refusal text", async () => {
    api.getOnboardingDraft.mockResolvedValue({ ok: false, kind: "forbidden" });
    expect(await reloadOnboardingDraftAction({ slug: "demo" })).toEqual({
      ok: false,
      access: "forbidden",
      message: DRAFT_FORBIDDEN,
    });
  });

  it("reports a project the caller cannot see as forbidden without naming it", async () => {
    api.getOnboardingDraft.mockResolvedValue({ ok: false, kind: "not_found" });
    expect(await reloadOnboardingDraftAction({ slug: "demo" })).toEqual({
      ok: false,
      access: "forbidden",
      message: "This project is not available to you.",
    });
  });

  it("keeps the sign-in message when the session has expired", async () => {
    api.getOnboardingDraft.mockResolvedValue({ ok: false, kind: "unauthorized" });
    expect(await reloadOnboardingDraftAction({ slug: "demo" })).toEqual({
      ok: false,
      access: "other",
      message: SIGN_IN_TEXT,
    });
  });

  it("reports a dropped connection as unavailable, so the editor keeps the input", async () => {
    api.getOnboardingDraft.mockResolvedValue({ ok: false, kind: "unavailable" });
    expect(await reloadOnboardingDraftAction({ slug: "demo" })).toEqual({
      ok: false,
      access: "unavailable",
      message: DRAFT_UNAVAILABLE,
    });
  });
});
