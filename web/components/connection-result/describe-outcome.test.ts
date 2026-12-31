import { describe, expect, it } from "vitest";
import { describeConnectionOutcome } from "./describe-outcome";

describe("describeConnectionOutcome", () => {
  it("names an unavailable simulated test with its reason and time", () => {
    const text = describeConnectionOutcome({
      ok: true,
      data: { status: "unavailable", reason: "simulated connection test", checked_at: "2026-12-31T10:00:00+00:00" },
    });
    expect(text).toBe("Unavailable. simulated connection test. checked 2026-12-31T10:00:00+00:00");
  });

  it("omits the reason and time when the API sends none", () => {
    expect(describeConnectionOutcome({ ok: true, data: { status: "not_tested", reason: null, checked_at: null } })).toBe(
      "Not tested",
    );
  });

  it("shows a failed request with its own message, not as unavailable", () => {
    expect(describeConnectionOutcome({ ok: false, message: "You cannot test connections in this project." })).toBe(
      "You cannot test connections in this project.",
    );
  });

  it("does not invent a label for an unknown status", () => {
    expect(describeConnectionOutcome({ ok: true, data: { status: "weird", reason: null, checked_at: null } })).toBe(
      "Unknown status",
    );
  });
});
