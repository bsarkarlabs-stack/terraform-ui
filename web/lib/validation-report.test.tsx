import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ValidationProgress } from "../components/ValidationProgress";
import type { ValidationReportOut, ValidationRunOut } from "./api/validation";
import { validationSource } from "./validation-report";

const SHA = "a".repeat(40);

function run(revision: number, status: ValidationRunOut["status"], extra: Partial<ValidationRunOut> = {}): ValidationRunOut {
  return {
    revision,
    status,
    mode: "simulated",
    base_sha: SHA,
    diff_sha256: "d".repeat(64),
    phases: [{ id: "fmt", state: status === "passed" ? "passed" : "failed" }],
    findings:
      status === "failed"
        ? [{ finding_code: "terraform_fmt", rule_id: "terraform-fmt", path: "stacks/net", line: 3, severity: "error", retryable: true }]
        : [],
    findings_total: status === "failed" ? 1 : 0,
    at: `2026-12-30T0${revision}:00:00Z`,
    ...extra,
  };
}

function report(extra: Partial<ValidationReportOut>): ValidationReportOut {
  return { code: "req-1", latest_revision: 1, max_attempts: 3, failed_attempts: 0, runs: [], commit: null, feedback: null, ...extra };
}

const html = (r: ValidationReportOut) => renderToStaticMarkup(<ValidationProgress source={validationSource(r)} />);

describe("validation report on the request page (F06)", () => {
  it("is empty before any submission", () => {
    expect(html(report({ latest_revision: null }))).toContain("No validation has run yet");
  });

  it("shows a failed run with its finding, phase, retries and simulated label", () => {
    const out = html(report({ failed_attempts: 1, runs: [run(1, "failed")] }));
    expect(out).toContain("Needs correction");
    expect(out).toContain("stacks/net:3");
    expect(out).toContain('Format check <span class="badge bad">Failed</span>');
    expect(out).toContain("1 of 3 attempt used");
    expect(out).toContain("Simulated validator. This is not a real check.");
  });

  it("shows the corrected resubmission with both runs and the local branch", () => {
    const out = html(
      report({
        latest_revision: 2,
        failed_attempts: 1,
        runs: [run(2, "passed"), run(1, "failed")],
        commit: { revision: 2, branch: "req/req-1", base_sha: SHA, commit_sha: "b".repeat(40), at: "x" },
      }),
    );
    expect(out).toContain("The commit is recorded on the request branch.");
    expect(out).toContain("req/req-1");
    expect(out).toContain("b".repeat(40));
    expect(out).toContain("<td>failed</td>");
    expect(out).toContain("No failed checks.");
  });

  it("does not present an old result as the state of a new submission", () => {
    const out = html(report({ latest_revision: 2, failed_attempts: 1, runs: [run(1, "failed")] }));
    expect(out).toContain("The latest submission has no validation result yet.");
    expect(out).toContain("No failed checks.");
    expect(out).not.toContain("stacks/net:3");
  });

  it("never reads an unavailable validator or a pass without a commit as more than it is", () => {
    const none = html(report({ runs: [run(1, "unavailable", { phases: [] })] }));
    expect(none).toContain("This is not a pass.");
    expect(none).not.toContain("Passed");
    expect(html(report({ runs: [run(1, "passed")] }))).toContain("No local commit is recorded yet.");
  });

  it("shows Failed when the retry limit is used and counts hidden findings", () => {
    const out = html(report({ failed_attempts: 3, runs: [run(1, "failed", { findings_total: 4 })] }));
    expect(out).toContain('<span class="badge bad">Failed</span>');
    expect(out).toContain("3 more findings are not shown.");
  });
});
