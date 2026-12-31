import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { ValidationFeedbackOut } from "../lib/api/validation";
import { ValidationFeedback } from "./validation-feedback";

// F06: the correction feedback panel renders each state from the view model. Markup is checked with
// renderToStaticMarkup, as in ValidationProgress.test.tsx. No API call and no event stream is involved here.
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

describe("ValidationFeedback (F06 correction feedback)", () => {
  it("shows the empty state when no feedback exists and no table", () => {
    const html = renderToStaticMarkup(<ValidationFeedback feedback={null} />);
    expect(html).toContain("Correction feedback");
    expect(html).toContain("No feedback yet");
    expect(html).not.toContain("<table");
  });

  it("shows a failed run with the status, attempt, retries, next action and the finding row", () => {
    const html = renderToStaticMarkup(<ValidationFeedback feedback={feedback()} />);
    expect(html).toContain('<span class="badge bad">Failed</span>');
    expect(html).toContain("Attempt 1 of 3");
    expect(html).toContain("2 retries left");
    expect(html).toContain("Correct the code in Cursor and submit it again.");
    expect(html).toContain("<code>tflint_rule</code>");
    expect(html).toContain("subnet.tf:12");
    expect(html).toContain("<code>unused_variable</code>");
    expect(html).toContain('role="status"');
  });

  it("uses the alert role for a terminal run and says no retries are left", () => {
    const html = renderToStaticMarkup(
      <ValidationFeedback feedback={feedback({ next_action: "operator_review", terminal: true, retries_remaining: 0 })} />,
    );
    expect(html).toContain('role="alert"');
    expect(html).toContain("No retries left");
    expect(html).toContain("An operator must review this request.");
  });

  it("shows a passed run with no findings to correct", () => {
    const html = renderToStaticMarkup(
      <ValidationFeedback feedback={feedback({ status: "passed", next_action: "none", findings: [], retries_remaining: 3 })} />,
    );
    expect(html).toContain("Passed");
    expect(html).toContain("No findings to correct.");
    expect(html).toContain("No action is needed.");
    expect(html).not.toContain("<table");
  });

  it("shows the checked base and diff in short form", () => {
    const html = renderToStaticMarkup(<ValidationFeedback feedback={feedback()} />);
    expect(html).toContain("abcdef123456");
    expect(html).toContain("0123456789ab");
  });

  it("never renders a raw next-action name or an unsafe finding code", () => {
    const html = renderToStaticMarkup(
      <ValidationFeedback
        feedback={feedback({
          next_action: "retry_later",
          status: "unavailable",
          findings: [
            { finding_code: "<img src=x onerror=alert(1)>", rule_id: "r", path: "a.tf", line: null, message_code: "m", severity: "x", retryable: true },
          ],
        })}
      />,
    );
    expect(html).toContain("Retry later.");
    expect(html).not.toContain("retry_later");
    expect(html).not.toContain("<img");
    expect(html).toContain("1 finding was not shown because their codes are not valid.");
  });
});
