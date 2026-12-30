// F.12 (display part): view model for the validation progress panel. Pure functions only: no React, no fetch, no
// clock. The panel is fed stub data for now. The API call and the SSE wiring are a later step and must not be added
// here. Every value that reaches the screen passes through this file, so the rules below are tested in one place.
//
// Rules:
// - Failure codes are short codes. Anything that is not a code (spaces, markup, paths, values) is dropped and counted,
//   never shown.
// - The list of failure codes is capped for display. When the cap hides codes, the view says how many, so nothing is
//   truncated silently.
// - The branch name must be `req/<request-code>`. Any other value (including `main`) is not shown.
// - The commit SHA must be a lowercase hex id of 7 to 40 characters. Any other value is not shown.
// - The error state shows fixed text. A code from the caller is shown only when it has the code format.

export const VALIDATION_STEP_STATES = ["pending", "running", "passed", "failed", "skipped", "unknown"] as const;
export type ValidationStepState = (typeof VALIDATION_STEP_STATES)[number];

export const VALIDATION_STATUSES = ["running", "validated", "needs_correction", "failed", "waiting", "unavailable"] as const;
export type ValidationStatus = (typeof VALIDATION_STATUSES)[number];

export interface ValidationStepInput {
  id: string;
  label: string;
  state: ValidationStepState;
}

export interface ValidationProgressData {
  status: ValidationStatus;
  steps: ValidationStepInput[];
  failureCodes: readonly string[];
  attempts: number;
  maxAttempts: number;
  branchName: string | null;
  commitSha: string | null;
  // Set from the validation report (F06). "simulated" is labelled so it is never read as a real check.
  mode?: "real" | "simulated" | null;
  baseSha?: string | null;
  findings?: readonly FindingInput[];
  findingsTotal?: number;
  history?: readonly HistoryInput[];
}

export interface FindingInput {
  code: string;
  ruleId: string;
  path: string;
  line: number | null;
  severity: string;
}

export interface HistoryInput {
  revision: number;
  status: "passed" | "failed" | "unavailable";
  mode: "real" | "simulated";
  findingsTotal: number;
  at: string;
}

export type ValidationProgressSource =
  | { kind: "empty" }
  | { kind: "loading" }
  | { kind: "error"; code?: string | null }
  | { kind: "ready"; data: ValidationProgressData };

// The display cap for failure codes. Codes beyond it are counted in the note, not dropped silently.
export const MAX_DISPLAYED_FAILURE_CODES = 10;

const FAILURE_CODE_PATTERN = /^[a-z][a-z0-9_]{0,63}$/;
const COMMIT_SHA_PATTERN = /^[0-9a-f]{7,40}$/;
const BRANCH_PATTERN = /^req\/[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const NOT_RECORDED = "Not recorded yet";

export type BadgeTone = "good" | "bad" | "attention" | "working" | "neutral";

export interface StepView {
  id: string;
  label: string;
  stateLabel: string;
  tone: BadgeTone;
  current: boolean;
}

export interface MessageView {
  tone: "info" | "success" | "warn" | "error";
  text: string;
}

export type ValidationProgressView =
  | { kind: "empty"; title: string; hint: string }
  | { kind: "loading"; label: string }
  | { kind: "error"; title: string; detail: string | null }
  | {
      kind: "ready";
      status: { label: string; tone: BadgeTone };
      message: MessageView;
      currentCheck: string;
      steps: StepView[];
      failureCodes: string[];
      failureNote: string | null;
      retryText: string;
      retryExhausted: boolean;
      branchText: string;
      commitText: string;
      modeText: string | null;
      baseText: string | null;
      findings: FindingInput[];
      findingsNote: string | null;
      history: HistoryInput[];
    };

const STATUS_VIEW: Record<ValidationStatus, { label: string; tone: BadgeTone; message: MessageView }> = {
  running: {
    label: "Running",
    tone: "working",
    message: { tone: "info", text: "Checks are running." },
  },
  validated: {
    label: "Validated",
    tone: "good",
    message: { tone: "success", text: "Validation passed. The commit is recorded on the request branch." },
  },
  needs_correction: {
    label: "Needs correction",
    tone: "attention",
    message: { tone: "warn", text: "Fix the reported checks in the code and submit the change again." },
  },
  failed: {
    label: "Failed",
    tone: "bad",
    message: { tone: "error", text: "The request failed validation and cannot be retried automatically." },
  },
  waiting: {
    label: "Waiting",
    tone: "neutral",
    message: { tone: "info", text: "The latest submission has no validation result yet." },
  },
  unavailable: {
    label: "Validator unavailable",
    tone: "attention",
    message: { tone: "warn", text: "The validator did not give a result. This is not a pass." },
  },
};

const STEP_STATE_VIEW: Record<ValidationStepState, { label: string; tone: BadgeTone }> = {
  pending: { label: "Waiting", tone: "neutral" },
  running: { label: "Running", tone: "working" },
  passed: { label: "Passed", tone: "good" },
  failed: { label: "Failed", tone: "bad" },
  skipped: { label: "Skipped", tone: "neutral" },
  unknown: { label: "No result", tone: "neutral" },
};

function isFailureCode(value: string): boolean {
  return FAILURE_CODE_PATTERN.test(value);
}

// Keeps only well-formed, unique failure codes. Returns the codes in order and how many entries were dropped.
export function sanitizeFailureCodes(codes: readonly string[]): { valid: string[]; invalidCount: number } {
  const valid: string[] = [];
  let invalidCount = 0;
  for (const code of codes) {
    if (!isFailureCode(code)) {
      invalidCount += 1;
    } else if (!valid.includes(code)) {
      valid.push(code);
    }
  }
  return { valid, invalidCount };
}

// A count the screen can show. Anything that is not a non-negative finite number becomes 0.
function nonNegativeCount(value: number): number {
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : 0;
}

export function formatRetryText(attempts: number, maxAttempts: number): { text: string; exhausted: boolean } {
  const max = Math.max(1, Number.isFinite(maxAttempts) ? Math.floor(maxAttempts) : 1);
  const used = Math.min(nonNegativeCount(attempts), max);
  const noun = used === 1 ? "attempt" : "attempts";
  return { text: `${used} of ${max} ${noun} used`, exhausted: used >= max };
}

export function formatBranchName(branchName: string | null): string {
  return branchName !== null && BRANCH_PATTERN.test(branchName) ? branchName : NOT_RECORDED;
}

export function formatCommitSha(commitSha: string | null): string {
  return commitSha !== null && COMMIT_SHA_PATTERN.test(commitSha) ? commitSha : NOT_RECORDED;
}

// The note under the failure codes. Null when nothing is hidden.
export function buildFailureNote(shownCount: number, totalValid: number, invalidCount: number): string | null {
  const parts: string[] = [];
  const hidden = totalValid - shownCount;
  if (hidden > 0) {
    parts.push(`${hidden} more failed ${hidden === 1 ? "check is" : "checks are"} not shown`);
  }
  if (invalidCount > 0) {
    parts.push(`${invalidCount} ${invalidCount === 1 ? "entry was" : "entries were"} dropped because it is not a valid code`);
  }
  return parts.length > 0 ? `${parts.join(". ")}.` : null;
}

function buildReadyView(data: ValidationProgressData): ValidationProgressView {
  const status = STATUS_VIEW[data.status];
  const running = data.steps.find((step) => step.state === "running");
  const { valid, invalidCount } = sanitizeFailureCodes(data.failureCodes);
  const shown = valid.slice(0, MAX_DISPLAYED_FAILURE_CODES);
  const retry = formatRetryText(data.attempts, data.maxAttempts);

  const findings = [...(data.findings ?? [])];
  const unshown = (data.findingsTotal ?? findings.length) - findings.length;
  const commitText = formatCommitSha(data.commitSha);
  // A pass without a recorded commit must not say that one exists.
  const message: MessageView =
    data.status === "validated" && commitText === NOT_RECORDED
      ? { tone: "success", text: "Validation passed. No local commit is recorded yet." }
      : status.message;

  return {
    kind: "ready",
    status: { label: status.label, tone: status.tone },
    message,
    currentCheck: running ? running.label : "No check is running.",
    steps: data.steps.map((step) => ({
      id: step.id,
      label: step.label,
      stateLabel: STEP_STATE_VIEW[step.state].label,
      tone: STEP_STATE_VIEW[step.state].tone,
      current: step.state === "running",
    })),
    failureCodes: shown,
    failureNote: buildFailureNote(shown.length, valid.length, invalidCount),
    retryText: retry.text,
    retryExhausted: retry.exhausted,
    branchText: formatBranchName(data.branchName),
    commitText,
    modeText:
      data.mode === "simulated"
        ? "Simulated validator. This is not a real check."
        : data.mode === "real"
          ? "Real validator"
          : null,
    baseText: data.baseSha && COMMIT_SHA_PATTERN.test(data.baseSha) ? data.baseSha : null,
    findings,
    findingsNote: unshown > 0 ? `${unshown} more ${unshown === 1 ? "finding is" : "findings are"} not shown.` : null,
    history: [...(data.history ?? [])],
  };
}

// Builds what the panel shows for one source state. Pure: the same input always gives the same view.
export function buildValidationProgressView(source: ValidationProgressSource): ValidationProgressView {
  switch (source.kind) {
    case "empty":
      return {
        kind: "empty",
        title: "No validation has run yet",
        hint: "Validation progress appears here after a code diff is submitted.",
      };
    case "loading":
      return { kind: "loading", label: "Loading validation progress" };
    case "error": {
      const code = source.code ?? null;
      return {
        kind: "error",
        title: "Validation progress could not be loaded",
        detail: code !== null && isFailureCode(code) ? `Reference: ${code}` : null,
      };
    }
    case "ready":
      return buildReadyView(source.data);
  }
}

// Stub data for the panel until the API is connected. The codes, the request code and the commit id are fake.
const STUB_STEPS: ValidationStepInput[] = [
  { id: "static_checks", label: "Path, type and deny-list checks", state: "passed" },
  { id: "fmt", label: "Format check", state: "passed" },
  { id: "init_validate", label: "Init and validate", state: "passed" },
  { id: "lint_scan", label: "Lint and security scan", state: "passed" },
  { id: "conflict", label: "Conflict check", state: "passed" },
  { id: "commit", label: "Local commit", state: "passed" },
];

export const VALIDATION_PROGRESS_STUBS = {
  empty: { kind: "empty" } satisfies ValidationProgressSource,
  loading: { kind: "loading" } satisfies ValidationProgressSource,
  error: { kind: "error", code: "stub_unavailable" } satisfies ValidationProgressSource,
  running: {
    kind: "ready",
    data: {
      status: "running",
      steps: [
        STUB_STEPS[0],
        STUB_STEPS[1],
        { ...STUB_STEPS[2], state: "running" },
        { ...STUB_STEPS[3], state: "pending" },
        { ...STUB_STEPS[4], state: "pending" },
        { ...STUB_STEPS[5], state: "pending" },
      ],
      failureCodes: [],
      attempts: 1,
      maxAttempts: 5,
      branchName: null,
      commitSha: null,
    },
  } satisfies ValidationProgressSource,
  needsCorrection: {
    kind: "ready",
    data: {
      status: "needs_correction",
      steps: [
        STUB_STEPS[0],
        { ...STUB_STEPS[1], state: "failed" },
        { ...STUB_STEPS[2], state: "skipped" },
        { ...STUB_STEPS[3], state: "skipped" },
        { ...STUB_STEPS[4], state: "skipped" },
        { ...STUB_STEPS[5], state: "skipped" },
      ],
      failureCodes: ["fmt_failed", "fmt_failed", "stub_code_with_space in value"],
      attempts: 2,
      maxAttempts: 5,
      branchName: null,
      commitSha: null,
    },
  } satisfies ValidationProgressSource,
  validated: {
    kind: "ready",
    data: {
      status: "validated",
      steps: STUB_STEPS,
      failureCodes: [],
      attempts: 1,
      maxAttempts: 5,
      branchName: "req/REQ-STUB-0001",
      commitSha: "0123456789abcdef0123456789abcdef01234567",
    },
  } satisfies ValidationProgressSource,
} as const;
