// F06: correction feedback view. Pure functions only: no React, no fetch. The feedback is the same shape Cursor gets
// (F04). This file turns it into fixed sentences and short codes for the request screen. Every value that reaches the
// screen passes through here.
//
// Rules:
// - Finding codes and message codes must be short codes. Anything else is dropped and counted, never shown.
// - Shown findings are capped. Hidden ones (cap or the API's omitted count) are counted in words.
// - The base and diff ids are shown only when they are hex. Otherwise "Not recorded".
// - Next actions map to fixed sentences. A value this screen does not know gets a neutral sentence.
// - The portal never writes Terraform. The text says that the correction is made in Cursor.
import type { ValidationFeedbackOut } from "./api/validation";

export const MAX_SHOWN_FEEDBACK_FINDINGS = 10;

const SHORT_CODE = /^[A-Za-z][A-Za-z0-9_.:-]{0,79}$/;
const HEX_ID = /^[0-9a-f]{7,64}$/;
const NOT_RECORDED = "Not recorded";

type Tone = "good" | "bad" | "attention" | "working" | "neutral";

export interface FeedbackFindingView {
  key: string;
  code: string;
  ruleId: string;
  location: string;
  messageCode: string;
  severity: string;
  retryable: boolean;
}

export type FeedbackView =
  | { kind: "none" }
  | {
      kind: "ready";
      status: { label: string; tone: Tone };
      attemptText: string;
      retriesText: string;
      terminal: boolean;
      nextActionText: string;
      findings: FeedbackFindingView[];
      droppedText: string | null;
      omittedText: string | null;
      baseText: string;
      diffText: string;
    };

const STATUS: Record<string, { label: string; tone: Tone }> = {
  passed: { label: "Passed", tone: "good" },
  failed: { label: "Failed", tone: "bad" },
  unavailable: { label: "Unavailable", tone: "attention" },
};

const NEXT_ACTION: Record<string, string> = {
  none: "No action is needed.",
  correct_and_resubmit: "Correct the code in Cursor and submit it again. The portal does not write Terraform.",
  retry_later: "Retry later. No correction is needed.",
  operator_review: "An operator must review this request. No retries are left.",
};

const UNKNOWN_ACTION = "Check the request state in the request history.";

function count(value: number): number {
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : 0;
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

function shortHex(value: string): string {
  return HEX_ID.test(value) ? value.slice(0, 12) : NOT_RECORDED;
}

export function buildFeedbackView(feedback: ValidationFeedbackOut | null): FeedbackView {
  if (feedback === null) return { kind: "none" };

  const status = Object.hasOwn(STATUS, feedback.status) ? STATUS[feedback.status] : { label: "Unknown", tone: "neutral" as Tone };
  const passed = feedback.status === "passed";
  const retries = count(feedback.retries_remaining);

  let retriesText: string;
  if (passed) retriesText = "Not needed";
  else if (feedback.terminal) retriesText = "No retries left";
  else retriesText = `${retries} ${retries === 1 ? "retry" : "retries"} left`;

  const valid: FeedbackFindingView[] = [];
  let dropped = 0;
  feedback.findings.forEach((f, index) => {
    if (!SHORT_CODE.test(f.finding_code) || !SHORT_CODE.test(f.message_code)) {
      dropped += 1;
      return;
    }
    if (valid.length >= MAX_SHOWN_FEEDBACK_FINDINGS) return;
    valid.push({
      key: `${f.rule_id}-${f.path}-${index}`,
      code: f.finding_code,
      ruleId: f.rule_id,
      location: f.line === null ? f.path : `${f.path}:${f.line}`,
      messageCode: f.message_code,
      severity: f.severity,
      retryable: f.retryable,
    });
  });

  const hidden = count(feedback.omitted_count) + (feedback.findings.length - dropped - valid.length);

  return {
    kind: "ready",
    status,
    attemptText: `Attempt ${count(feedback.attempt)} of ${count(feedback.max_attempts)}`,
    retriesText,
    terminal: feedback.terminal,
    nextActionText: Object.hasOwn(NEXT_ACTION, feedback.next_action) ? NEXT_ACTION[feedback.next_action] : UNKNOWN_ACTION,
    findings: valid,
    droppedText:
      dropped === 0 ? null : `${plural(dropped, "finding was", "findings were")} not shown because their codes are not valid.`,
    omittedText: hidden === 0 ? null : `${hidden} more ${hidden === 1 ? "finding is" : "findings are"} not shown.`,
    baseText: shortHex(feedback.base_sha),
    diffText: shortHex(feedback.diff_sha256),
  };
}
