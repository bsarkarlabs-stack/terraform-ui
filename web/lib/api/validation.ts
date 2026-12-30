// Validation report of one request (F06). Server-only. Mirrors api/app/routers/validation_api.py.
import { apiGet, segment, type ApiResult } from "./client";

export type ValidationRunOut = {
  revision: number;
  status: "passed" | "failed" | "unavailable";
  mode: "real" | "simulated";
  base_sha: string;
  diff_sha256: string;
  phases: { id: string; state: "passed" | "failed" | "skipped" | "unknown" }[];
  findings: {
    finding_code: string;
    rule_id: string;
    path: string;
    line: number | null;
    severity: string;
    retryable: boolean;
  }[];
  findings_total: number;
  at: string;
};

export type ValidationReportOut = {
  code: string;
  latest_revision: number | null;
  max_attempts: number;
  failed_attempts: number;
  runs: ValidationRunOut[];
  commit: { revision: number; branch: string; base_sha: string; commit_sha: string; at: string } | null;
};

export function getValidationReport(slug: string, code: string): Promise<ApiResult<ValidationReportOut>> {
  return apiGet<ValidationReportOut>(`/api/v1/projects/${segment(slug)}/requests/${segment(code)}/validation`);
}
