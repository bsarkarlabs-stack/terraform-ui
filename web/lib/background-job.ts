// J01 background run: pure helpers for the request page. No I/O, so they are unit-tested directly. The API decides every
// rule (one queued job per request, who may queue, run or cancel); these only choose what the page offers.
// Simulated work only: nothing here starts real unattended execution.

export type BackgroundAttempt = {
  attempt_no: number;
  status: string;
  end_reason: string | null;
  started_at: string;
  ended_at: string | null;
};

export type BackgroundJob = {
  job_id: string;
  status: string;
  finished_at: string | null;
  attempts: BackgroundAttempt[];
};

export type RunOutcome = { started: boolean; reason: string; job: BackgroundJob | null };

export const SIMULATED_NOTE = "Simulated work only. Nothing runs unattended in this release.";

const JOB_STATUS_LABELS: Record<string, string> = {
  queued: "Queued",
  running: "Running",
  succeeded: "Succeeded",
  failed: "Failed",
  cancelled: "Cancelled",
};

// The API's run reasons. A reason it does not know is shown as a general refusal, never as the raw text.
const RUN_REASON_LABELS: Record<string, string> = {
  NotConfigured: "No background executor is configured here, so the job stays queued.",
};

export function jobStatusLabel(status: string): string {
  return JOB_STATUS_LABELS[status] ?? "Unknown";
}

export function runReasonLabel(reason: string): string {
  return RUN_REASON_LABELS[reason] ?? "The job did not start.";
}

// A job may be queued when the request has no job yet, or its latest job has finished.
export function canQueue(job: BackgroundJob | null): boolean {
  return job === null || (job.status !== "queued" && job.status !== "running");
}

// Run and cancel are offered only for a queued job.
export function canRun(job: BackgroundJob | null): boolean {
  return job?.status === "queued";
}

export function canCancel(job: BackgroundJob | null): boolean {
  return job?.status === "queued";
}
