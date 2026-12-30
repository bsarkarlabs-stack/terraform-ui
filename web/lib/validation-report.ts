// Turns the validation report of the API into the source of the validation panel (F06). Pure.
import type { ValidationReportOut } from "./api/validation";
import type { ValidationProgressSource, ValidationStatus } from "./validation-progress";

const PHASE_LABELS: Record<string, string> = {
  pre_init: "Path, type and deny-list checks",
  fmt: "Format check",
  tflint: "Lint",
  trivy: "Security scan",
  init: "Init",
  validate: "Validate",
};

export function validationSource(report: ValidationReportOut): ValidationProgressSource {
  if (report.latest_revision === null) return { kind: "empty" };
  // Only a result of the latest submission describes the current state. Older ones are history.
  const current = report.runs.find((run) => run.revision === report.latest_revision);
  let status: ValidationStatus = "waiting";
  if (current?.status === "passed") status = "validated";
  else if (current?.status === "unavailable") status = "unavailable";
  else if (current) status = report.failed_attempts >= report.max_attempts ? "failed" : "needs_correction";

  return {
    kind: "ready",
    data: {
      status,
      steps: Object.entries(PHASE_LABELS).map(([id, label]) => ({
        id,
        label,
        state: current ? (current.phases.find((p) => p.id === id)?.state ?? "unknown") : "pending",
      })),
      failureCodes: current?.status === "failed" ? current.findings.map((f) => f.finding_code) : [],
      attempts: report.failed_attempts,
      maxAttempts: report.max_attempts,
      branchName: report.commit?.branch ?? null,
      commitSha: report.commit?.commit_sha ?? null,
      mode: current?.mode ?? null,
      baseSha: report.commit?.base_sha ?? current?.base_sha ?? null,
      findings: (current?.findings ?? []).map((f) => ({
        code: f.finding_code,
        ruleId: f.rule_id,
        path: f.path,
        line: f.line,
        severity: f.severity,
      })),
      findingsTotal: current?.findings_total ?? 0,
      history: report.runs.map((run) => ({
        revision: run.revision,
        status: run.status,
        mode: run.mode,
        findingsTotal: run.findings_total,
        at: run.at,
      })),
    },
  };
}
