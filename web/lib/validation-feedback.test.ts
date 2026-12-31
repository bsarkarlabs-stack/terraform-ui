import { describe, expect, it } from "vitest";
import type { ValidationFeedbackOut } from "./api/validation";
import { buildFeedbackView, MAX_SHOWN_FEEDBACK_FINDINGS } from "./validation-feedback";

// F06: correction feedback view (the same shape Cursor receives, F04). Pure: no React, no fetch.
function feedback(overrides: Partial<ValidationFeedbackOut> = {}): ValidationFeedbackOut {
  return {
    request_id: "req-0303",
    status: "failed",
    attempt: 1,
    max_attempts: 3,
    retries_remaining: 2,
    terminal: false,
    next_action: "correct_and_resubmit",
    findings: [
      {
        finding_code: "tflint_rule",
        rule_id: "terraform_unused_declarations",
        path: "subnet.tf",
        line: 12,
        message_code: "unused_variable",
        severity: "warning",
        retryable: true,
      },
    ],
    omitted_count: 0,
    base_sha: "abcdef1234567890abcdef1234567890abcdef12",
    diff_sha256: "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
    mode: "simulated",
    ...overrides,
  };
}

describe("buildFeedbackView (F06 correction feedback)", () => {
  it("returns the none view when there is no feedback yet", () => {
    expect(buildFeedbackView(null)).toEqual({ kind: "none" });
  });

  it("shows a failed run with the attempt, retries left and the next action in plain words", () => {
    const view = buildFeedbackView(feedback());
    expect(view.kind).toBe("ready");
    if (view.kind !== "ready") return;
    expect(view.status).toEqual({ label: "Failed", tone: "bad" });
    expect(view.attemptText).toBe("Attempt 1 of 3");
    expect(view.retriesText).toBe("2 retries left");
    expect(view.nextActionText).toContain("Correct the code in Cursor and submit it again");
    expect(view.nextActionText).toContain("does not write Terraform");
    expect(view.terminal).toBe(false);
  });

  it("maps every known next action to a fixed sentence and never shows a raw action name", () => {
    const retry = buildFeedbackView(feedback({ status: "unavailable", next_action: "retry_later" }));
    const review = buildFeedbackView(feedback({ next_action: "operator_review", terminal: true, retries_remaining: 0 }));
    const none = buildFeedbackView(feedback({ status: "passed", next_action: "none", findings: [], retries_remaining: 3 }));
    expect(retry.kind === "ready" && retry.nextActionText).toContain("Retry later");
    expect(review.kind === "ready" && review.nextActionText).toContain("operator must review");
    expect(none.kind === "ready" && none.nextActionText).toBe("No action is needed.");
    for (const view of [retry, review, none]) {
      expect(view.kind === "ready" && view.nextActionText).not.toMatch(/correct_and_resubmit|retry_later|operator_review/);
    }
  });

  it("shows no retries left when the run is terminal", () => {
    const view = buildFeedbackView(feedback({ next_action: "operator_review", terminal: true, retries_remaining: 0 }));
    expect(view.kind === "ready" && view.retriesText).toBe("No retries left");
    expect(view.kind === "ready" && view.terminal).toBe(true);
  });

  it("shows a passed run as not needing retries", () => {
    const view = buildFeedbackView(feedback({ status: "passed", next_action: "none", findings: [], retries_remaining: 3 }));
    expect(view.kind === "ready" && view.status).toEqual({ label: "Passed", tone: "good" });
    expect(view.kind === "ready" && view.retriesText).toBe("Not needed");
  });

  it("keeps only the fields the screen needs for each finding, and shows the line only when there is one", () => {
    const view = buildFeedbackView(
      feedback({
        findings: [
          { finding_code: "tflint_rule", rule_id: "r1", path: "a.tf", line: 3, message_code: "m1", severity: "error", retryable: true },
          { finding_code: "trivy_rule", rule_id: "r2", path: "b.tf", line: null, message_code: "m2", severity: "low", retryable: false },
        ],
      }),
    );
    if (view.kind !== "ready") throw new Error("expected ready");
    expect(view.findings).toEqual([
      { key: "r1-a.tf-0", code: "tflint_rule", ruleId: "r1", location: "a.tf:3", messageCode: "m1", severity: "error", retryable: true },
      { key: "r2-b.tf-1", code: "trivy_rule", ruleId: "r2", location: "b.tf", messageCode: "m2", severity: "low", retryable: false },
    ]);
  });

  it("drops a finding whose code or message code is not a short code, and counts it", () => {
    const view = buildFeedbackView(
      feedback({
        findings: [
          { finding_code: "<script>x</script>", rule_id: "r1", path: "a.tf", line: 1, message_code: "m1", severity: "error", retryable: true },
          { finding_code: "ok_code", rule_id: "r2", path: "b.tf", line: 2, message_code: "has space", severity: "error", retryable: true },
        ],
      }),
    );
    if (view.kind !== "ready") throw new Error("expected ready");
    expect(view.findings).toEqual([]);
    expect(view.droppedText).toBe("2 findings were not shown because their codes are not valid.");
  });

  it("caps the shown findings and says how many were hidden, including the API's omitted count", () => {
    const many = Array.from({ length: MAX_SHOWN_FEEDBACK_FINDINGS + 3 }, (_, i) => ({
      finding_code: `code_${i}`,
      rule_id: `rule_${i}`,
      path: "a.tf",
      line: i + 1,
      message_code: "m",
      severity: "error",
      retryable: true,
    }));
    const view = buildFeedbackView(feedback({ findings: many, omitted_count: 4 }));
    if (view.kind !== "ready") throw new Error("expected ready");
    expect(view.findings).toHaveLength(MAX_SHOWN_FEEDBACK_FINDINGS);
    expect(view.omittedText).toBe(`${3 + 4} more findings are not shown.`);
  });

  it("shows the checked base and diff only when they have the expected hex format", () => {
    const view = buildFeedbackView(feedback());
    if (view.kind !== "ready") throw new Error("expected ready");
    expect(view.baseText).toBe("abcdef123456");
    expect(view.diffText).toBe("0123456789ab");
    const bad = buildFeedbackView(feedback({ base_sha: "<b>", diff_sha256: "not hex" }));
    if (bad.kind !== "ready") throw new Error("expected ready");
    expect(bad.baseText).toBe("Not recorded");
    expect(bad.diffText).toBe("Not recorded");
  });

  it("shows fixed text for an unknown status or action from a newer API", () => {
    const view = buildFeedbackView(feedback({ status: "queued" as ValidationFeedbackOut["status"], next_action: "surprise" }));
    if (view.kind !== "ready") throw new Error("expected ready");
    expect(view.status).toEqual({ label: "Unknown", tone: "neutral" });
    expect(view.nextActionText).toBe("Check the request state in the request history.");
  });

  it("sanitises counts so a negative or non-numeric value never reaches the screen", () => {
    const view = buildFeedbackView(feedback({ attempt: -1, max_attempts: Number.NaN, retries_remaining: -5 }));
    if (view.kind !== "ready") throw new Error("expected ready");
    expect(view.attemptText).toBe("Attempt 0 of 0");
    expect(view.retriesText).toBe("0 retries left");
  });
});
