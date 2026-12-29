import { describe, expect, it } from "vitest";
import {
  MAX_DISPLAYED_FAILURE_CODES,
  VALIDATION_PROGRESS_STUBS,
  buildFailureNote,
  buildValidationProgressView,
  formatBranchName,
  formatCommitSha,
  formatRetryText,
  sanitizeFailureCodes,
  type ValidationProgressData,
  type ValidationProgressSource,
  type ValidationProgressView,
} from "./validation-progress";

const SHA = "0123456789abcdef0123456789abcdef01234567";

function readyData(overrides: Partial<ValidationProgressData> = {}): ValidationProgressData {
  return {
    status: "running",
    steps: [{ id: "fmt", label: "Format check", state: "running" }],
    failureCodes: [],
    attempts: 1,
    maxAttempts: 5,
    branchName: null,
    commitSha: null,
    ...overrides,
  };
}

function ready(overrides: Partial<ValidationProgressData> = {}): Extract<ValidationProgressView, { kind: "ready" }> {
  const view = buildValidationProgressView({ kind: "ready", data: readyData(overrides) });
  if (view.kind !== "ready") throw new Error(`expected ready view, got ${view.kind}`);
  return view;
}

describe("validation progress states (F12-2)", () => {
  it("shows the empty state with fixed text", () => {
    const view = buildValidationProgressView({ kind: "empty" });
    expect(view).toEqual({
      kind: "empty",
      title: "No validation has run yet",
      hint: "Validation progress appears here after a code diff is submitted.",
    });
  });

  it("shows the loading state", () => {
    expect(buildValidationProgressView({ kind: "loading" })).toEqual({
      kind: "loading",
      label: "Loading validation progress",
    });
  });

  it("shows fixed error text and no detail when no code is given", () => {
    const view = buildValidationProgressView({ kind: "error" });
    expect(view).toEqual({
      kind: "error",
      title: "Validation progress could not be loaded",
      detail: null,
    });
  });

  it("shows a reference code in the error state only when it has the code format", () => {
    expect(buildValidationProgressView({ kind: "error", code: "validator_unavailable" })).toMatchObject({
      kind: "error",
      detail: "Reference: validator_unavailable",
    });
  });

  it("never echoes an error code that is not in the code format", () => {
    const hostile = "<script>alert(1)</script>";
    const view = buildValidationProgressView({ kind: "error", code: hostile });
    expect(view).toMatchObject({ kind: "error", detail: null });
    expect(JSON.stringify(view)).not.toContain("script");
  });

  it("shows the success state as validated with the success message", () => {
    const view = ready({ status: "validated", steps: [], branchName: "req/REQ-0001", commitSha: SHA });
    expect(view.status).toEqual({ label: "Validated", tone: "good" });
    expect(view.message).toEqual({
      tone: "success",
      text: "Validation passed. The commit is recorded on the request branch.",
    });
  });

  it("shows the needs-correction state with the correction message", () => {
    const view = ready({ status: "needs_correction" });
    expect(view.status).toEqual({ label: "Needs correction", tone: "attention" });
    expect(view.message.tone).toBe("warn");
  });

  it("shows the failed state with the error message", () => {
    const view = ready({ status: "failed" });
    expect(view.status).toEqual({ label: "Failed", tone: "bad" });
    expect(view.message.tone).toBe("error");
  });

  it("shows the running state with the info message", () => {
    const view = ready({ status: "running" });
    expect(view.status).toEqual({ label: "Running", tone: "working" });
    expect(view.message).toEqual({ tone: "info", text: "Checks are running." });
  });

  it("builds every stub without throwing and gives the expected kind", () => {
    const expected: Record<keyof typeof VALIDATION_PROGRESS_STUBS, ValidationProgressView["kind"]> = {
      empty: "empty",
      loading: "loading",
      error: "error",
      running: "ready",
      needsCorrection: "ready",
      validated: "ready",
    };
    for (const [name, source] of Object.entries(VALIDATION_PROGRESS_STUBS)) {
      expect(buildValidationProgressView(source as ValidationProgressSource).kind, name).toBe(
        expected[name as keyof typeof expected],
      );
    }
  });
});

describe("validation steps (F12-2)", () => {
  it("maps each step state to a label and a badge tone", () => {
    const view = ready({
      steps: [
        { id: "a", label: "A", state: "pending" },
        { id: "b", label: "B", state: "running" },
        { id: "c", label: "C", state: "passed" },
        { id: "d", label: "D", state: "failed" },
        { id: "e", label: "E", state: "skipped" },
      ],
    });
    expect(view.steps.map((s) => [s.stateLabel, s.tone])).toEqual([
      ["Waiting", "neutral"],
      ["Running", "working"],
      ["Passed", "good"],
      ["Failed", "bad"],
      ["Skipped", "neutral"],
    ]);
  });

  it("marks only the running step as current and names it as the current check", () => {
    const view = ready({
      steps: [
        { id: "a", label: "Format check", state: "passed" },
        { id: "b", label: "Init and validate", state: "running" },
        { id: "c", label: "Local commit", state: "pending" },
      ],
    });
    expect(view.steps.map((s) => s.current)).toEqual([false, true, false]);
    expect(view.currentCheck).toBe("Init and validate");
  });

  it("says no check is running when no step is running", () => {
    const view = ready({ steps: [{ id: "a", label: "Format check", state: "passed" }] });
    expect(view.currentCheck).toBe("No check is running.");
    expect(view.steps.some((s) => s.current)).toBe(false);
  });

  it("keeps the step order", () => {
    const view = ready({
      steps: [
        { id: "z", label: "Z", state: "passed" },
        { id: "a", label: "A", state: "passed" },
      ],
    });
    expect(view.steps.map((s) => s.id)).toEqual(["z", "a"]);
  });
});

describe("failure codes (F12-2, sanitised)", () => {
  it("keeps well-formed codes and removes duplicates, keeping the first order", () => {
    expect(sanitizeFailureCodes(["fmt_failed", "validate_failed", "fmt_failed"])).toEqual({
      valid: ["fmt_failed", "validate_failed"],
      invalidCount: 0,
    });
  });

  it("drops and counts anything that is not a code", () => {
    const result = sanitizeFailureCodes([
      "fmt_failed",
      "Has Upper",
      "has space",
      "../etc/passwd",
      "<b>x</b>",
      "",
      "1starts_with_digit",
      "a".repeat(65),
      "FAKE_TOKEN_FOR_TEST",
    ]);
    expect(result.valid).toEqual(["fmt_failed"]);
    expect(result.invalidCount).toBe(8);
  });

  it("accepts a code at the 64 character limit and rejects one above it", () => {
    expect(sanitizeFailureCodes(["a".repeat(64)]).valid).toHaveLength(1);
    expect(sanitizeFailureCodes(["a".repeat(65)]).valid).toHaveLength(0);
  });

  it("renders only sanitised codes in the ready view", () => {
    const view = ready({ failureCodes: ["fmt_failed", "<img src=x onerror=alert(1)>"] });
    expect(view.failureCodes).toEqual(["fmt_failed"]);
    expect(view.failureNote).toBe("1 entry was dropped because it is not a valid code.");
  });

  it("caps the displayed codes and says how many are not shown", () => {
    const codes = Array.from({ length: MAX_DISPLAYED_FAILURE_CODES + 3 }, (_, i) => `check_${i}`);
    const view = ready({ failureCodes: codes });
    expect(view.failureCodes).toHaveLength(MAX_DISPLAYED_FAILURE_CODES);
    expect(view.failureCodes[0]).toBe("check_0");
    expect(view.failureNote).toBe("3 more failed checks are not shown.");
  });

  it("shows no note when nothing is hidden", () => {
    const view = ready({ failureCodes: ["fmt_failed"] });
    expect(view.failureCodes).toEqual(["fmt_failed"]);
    expect(view.failureNote).toBeNull();
  });

  it("builds a note that names both kinds of hidden entries", () => {
    expect(buildFailureNote(10, 11, 2)).toBe(
      "1 more failed check is not shown. 2 entries were dropped because it is not a valid code.",
    );
    expect(buildFailureNote(10, 10, 0)).toBeNull();
  });

  it("shows no failed codes as an empty list with no note", () => {
    const view = ready({ failureCodes: [] });
    expect(view.failureCodes).toEqual([]);
    expect(view.failureNote).toBeNull();
  });
});

describe("retry count (F12-2)", () => {
  it("reports attempts used out of the limit", () => {
    expect(formatRetryText(2, 5)).toEqual({ text: "2 of 5 attempts used", exhausted: false });
  });

  it("uses the singular for one attempt", () => {
    expect(formatRetryText(1, 5).text).toBe("1 of 5 attempt used");
  });

  it("marks the limit as reached when attempts equal the maximum", () => {
    expect(formatRetryText(5, 5)).toEqual({ text: "5 of 5 attempts used", exhausted: true });
  });

  it("never shows more attempts than the limit", () => {
    expect(formatRetryText(9, 5)).toEqual({ text: "5 of 5 attempts used", exhausted: true });
  });

  it("treats a negative, NaN or infinite attempt count as zero", () => {
    expect(formatRetryText(-3, 5).text).toBe("0 of 5 attempts used");
    expect(formatRetryText(Number.NaN, 5).text).toBe("0 of 5 attempts used");
    expect(formatRetryText(Number.POSITIVE_INFINITY, 5).text).toBe("0 of 5 attempts used");
  });

  it("floors a fractional count and keeps the limit at least one", () => {
    expect(formatRetryText(1.9, 5).text).toBe("1 of 5 attempt used");
    expect(formatRetryText(0, 0)).toEqual({ text: "0 of 1 attempts used", exhausted: false });
  });
});

describe("branch and commit display (F12-2)", () => {
  it("shows a branch in the req/<code> form", () => {
    expect(formatBranchName("req/REQ-0001")).toBe("req/REQ-0001");
  });

  it("does not show main or any other name", () => {
    for (const name of ["main", "refs/heads/main", "feature/x", "req/", "req/../main", "req/a b", "req/-x"]) {
      expect(formatBranchName(name), name).toBe("Not recorded yet");
    }
    expect(formatBranchName(null)).toBe("Not recorded yet");
  });

  it("shows a commit id of 7 to 40 lowercase hex characters", () => {
    expect(formatCommitSha("abc1234")).toBe("abc1234");
    expect(formatCommitSha(SHA)).toBe(SHA);
  });

  it("does not show a commit id that is too short, too long, uppercase or not hex", () => {
    for (const sha of ["abc123", "A".repeat(7), "g".repeat(10), "a".repeat(41), "abc 1234"]) {
      expect(formatCommitSha(sha), sha).toBe("Not recorded yet");
    }
    expect(formatCommitSha(null)).toBe("Not recorded yet");
  });

  it("puts the branch and commit into the ready view", () => {
    const view = ready({ status: "validated", steps: [], branchName: "req/REQ-0002", commitSha: SHA });
    expect(view.branchText).toBe("req/REQ-0002");
    expect(view.commitText).toBe(SHA);
  });
});
