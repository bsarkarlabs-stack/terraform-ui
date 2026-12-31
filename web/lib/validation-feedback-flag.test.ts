import { beforeEach, describe, expect, it, vi } from "vitest";

// The API answer is replaced here: the flag helper only decides how to read it.
const answer: { value: unknown } = { value: { ok: false } };
vi.mock("./api/client", () => ({ apiGet: async () => answer.value }));

import { flagIsOn, validationFeedbackEnabled, VALIDATION_FEEDBACK_FLAG } from "./validation-feedback-flag";

describe("validation feedback flag (F06, D-035)", () => {
  beforeEach(() => {
    answer.value = { ok: false };
  });

  it("uses the flag name the API must define", () => {
    expect(VALIDATION_FEEDBACK_FLAG).toBe("validation_feedback");
  });

  it("is on only for a literal true", () => {
    expect(flagIsOn({ validation_feedback: true }, "validation_feedback")).toBe(true);
    expect(flagIsOn({ validation_feedback: false }, "validation_feedback")).toBe(false);
    expect(flagIsOn({ validation_feedback: "true" }, "validation_feedback")).toBe(false);
    expect(flagIsOn({ validation_feedback: 1 }, "validation_feedback")).toBe(false);
    expect(flagIsOn({}, "validation_feedback")).toBe(false);
  });

  it("is off when the API does not answer", async () => {
    answer.value = { ok: false, kind: "unavailable" };
    expect(await validationFeedbackEnabled()).toBe(false);
  });

  it("is off when the API does not list the flag (default)", async () => {
    answer.value = { ok: true, data: { plan_and_approval: true } };
    expect(await validationFeedbackEnabled()).toBe(false);
  });

  it("is on when the API lists the flag as true", async () => {
    answer.value = { ok: true, data: { validation_feedback: true } };
    expect(await validationFeedbackEnabled()).toBe(true);
  });
});
