import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { VALIDATION_PROGRESS_STUBS, type ValidationProgressSource } from "../lib/validation-progress";
import { ValidationProgress } from "./ValidationProgress";

// F12-2 (display part): the panel renders each state from the view model. No API call and no event stream are tested
// here, because the component has no wiring. The markup is checked with renderToStaticMarkup, as in OperationChoice.test.
function render(source: ValidationProgressSource): string {
  return renderToStaticMarkup(<ValidationProgress source={source} />);
}

describe("ValidationProgress empty, loading and error states (F12-2)", () => {
  it("shows the empty state and no step list", () => {
    const html = render({ kind: "empty" });
    expect(html).toContain("No validation has run yet");
    expect(html).toContain("Validation progress appears here after a code diff is submitted.");
    expect(html).not.toContain("<ol");
  });

  it("shows the loading state with a status role", () => {
    const html = render({ kind: "loading" });
    expect(html).toContain('role="status"');
    expect(html).toContain("Loading validation progress");
    expect(html).not.toContain("<ol");
  });

  it("shows the error state with an alert role and fixed text", () => {
    const html = render({ kind: "error" });
    expect(html).toContain('role="alert"');
    expect(html).toContain("Validation progress could not be loaded");
    expect(html).toContain("Try again later. Details are not shown here.");
    expect(html).not.toContain("Reference:");
  });

  it("does not render an error code that is not in the code format", () => {
    const html = render({ kind: "error", code: "<img src=x onerror=alert(1)>" });
    expect(html).not.toContain("<img");
    expect(html).not.toContain("Reference:");
  });

  it("shows a valid error code as a reference", () => {
    expect(render({ kind: "error", code: "validator_unavailable" })).toContain("Reference: validator_unavailable");
  });
});

describe("ValidationProgress ready states (F12-2)", () => {
  it("shows the success state with the badge, the branch and the commit id", () => {
    const html = render(VALIDATION_PROGRESS_STUBS.validated);
    expect(html).toContain('<span class="badge good">Validated</span>');
    expect(html).toContain("Validation passed. The commit is recorded on the request branch.");
    expect(html).toContain("req/REQ-STUB-0001");
    expect(html).toContain("0123456789abcdef0123456789abcdef01234567");
    expect(html).toContain("1 of 5 attempt used");
  });

  it("lists every step in order with its state badge", () => {
    const html = render(VALIDATION_PROGRESS_STUBS.validated);
    const items = html.match(/<li[^>]*>[\s\S]*?<\/li>/g) ?? [];
    expect(items).toHaveLength(6);
    expect(items[0]).toContain("Path, type and deny-list checks");
    expect(items[0]).toContain('<span class="badge good">Passed</span>');
    expect(items[5]).toContain("Local commit");
  });

  it("marks the running step as current", () => {
    const html = render(VALIDATION_PROGRESS_STUBS.running);
    const current = html.match(/<li class="current"[^>]*>[\s\S]*?<\/li>/g) ?? [];
    expect(current).toHaveLength(1);
    expect(current[0]).toContain("Init and validate");
    expect(current[0]).toContain('aria-current="step"');
    expect(html).toContain("<strong>Current check:</strong> Init and validate");
  });

  it("shows the running state with the info alert and no branch or commit yet", () => {
    const html = render(VALIDATION_PROGRESS_STUBS.running);
    expect(html).toContain('<span class="badge working">Running</span>');
    expect(html).toContain("Checks are running.");
    expect(html.match(/Not recorded yet/g)).toHaveLength(2);
  });

  it("shows sanitised failure codes once each and drops the unsafe entry", () => {
    const html = render(VALIDATION_PROGRESS_STUBS.needsCorrection);
    expect(html).toContain('<span class="badge attention">Needs correction</span>');
    expect(html.match(/<code>fmt_failed<\/code>/g)).toHaveLength(1);
    expect(html).not.toContain("stub_code_with_space");
    expect(html).toContain("1 entry was dropped because it is not a valid code.");
  });

  it("shows the failed state with the error alert", () => {
    const html = render({
      kind: "ready",
      data: {
        status: "failed",
        steps: [{ id: "fmt", label: "Format check", state: "failed" }],
        failureCodes: ["retry_limit"],
        attempts: 5,
        maxAttempts: 5,
        branchName: null,
        commitSha: null,
      },
    });
    expect(html).toContain('<span class="badge bad">Failed</span>');
    expect(html).toContain('role="alert"');
    expect(html).toContain("<code>retry_limit</code>");
    expect(html).toContain("5 of 5 attempts used. No retries left.");
  });

  it("shows the hidden-codes note when the display cap applies", () => {
    const codes = Array.from({ length: 12 }, (_, i) => `check_${i}`);
    const html = render({
      kind: "ready",
      data: {
        status: "needs_correction",
        steps: [],
        failureCodes: codes,
        attempts: 2,
        maxAttempts: 5,
        branchName: null,
        commitSha: null,
      },
    });
    expect(html.match(/<code>check_/g)).toHaveLength(10);
    expect(html).toContain("2 more failed checks are not shown.");
  });

  it("uses the failure list placeholder when no check failed", () => {
    const html = render(VALIDATION_PROGRESS_STUBS.validated);
    expect(html).toContain("No failed checks.");
    expect(html).not.toContain("<code>");
  });
});

describe("ValidationProgress markup safety (F12-2)", () => {
  it("renders no form, button, link or script in any state", () => {
    const sources: ValidationProgressSource[] = [
      { kind: "empty" },
      { kind: "loading" },
      { kind: "error", code: "<script>x</script>" },
      ...Object.values(VALIDATION_PROGRESS_STUBS),
    ];
    for (const source of sources) {
      const html = render(source);
      expect(html).not.toMatch(/<(script|form|button|a|input)[\s>]/);
    }
  });

  it("never shows a branch named main", () => {
    const html = render({
      kind: "ready",
      data: {
        status: "validated",
        steps: [],
        failureCodes: [],
        attempts: 1,
        maxAttempts: 5,
        branchName: "main",
        commitSha: null,
      },
    });
    expect(html).not.toContain(">main<");
    expect(html).toContain("Not recorded yet");
  });
});
