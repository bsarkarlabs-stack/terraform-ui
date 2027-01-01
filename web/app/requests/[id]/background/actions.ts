"use server";

// J01 background run: server actions for the request page. Server-only. The API decides every rule, and the flag is
// checked here first so a disabled feature does nothing. Nothing is started outside the simulated executor.
import { explainFailure } from "@/lib/actions/result";
import type { ApiFailure } from "@/lib/api/client";
import { cancelBackgroundJob, getBackgroundJob, queueBackgroundJob, runBackgroundJob } from "@/lib/api/background-jobs";
import type { BackgroundJob, RunOutcome } from "@/lib/background-job";
import { featureEnabled } from "@/lib/features";

const UNAVAILABLE = "Background runs are not available.";

export type JobResult<T> = { ok: true; data: T } | { ok: false; message: string };

// The fixed message for a failed call: the shared wording, with a line for the one case this page explains.
function failureMessage(failure: ApiFailure, what: string, conflictText: string): string {
  const explained = explainFailure(failure, what, conflictText);
  return explained.ok ? UNAVAILABLE : explained.message;
}

export async function queueJobAction(slug: string, code: string): Promise<JobResult<BackgroundJob>> {
  if (!(await featureEnabled("background_runs"))) return { ok: false, message: UNAVAILABLE };
  const result = await queueBackgroundJob(slug, code);
  if (!result.ok) {
    const message = failureMessage(result, "queuing a background job", "This request already has an open background job.");
    return { ok: false, message };
  }
  return { ok: true, data: result.data };
}

export async function runJobAction(slug: string, code: string): Promise<JobResult<RunOutcome>> {
  if (!(await featureEnabled("background_runs"))) return { ok: false, message: UNAVAILABLE };
  const result = await runBackgroundJob(slug, code);
  if (!result.ok) {
    const message = failureMessage(result, "starting a background job", "The job is not in a state that can run.");
    return { ok: false, message };
  }
  return { ok: true, data: result.data };
}

export async function cancelJobAction(slug: string, code: string): Promise<JobResult<{ cancelled: boolean }>> {
  if (!(await featureEnabled("background_runs"))) return { ok: false, message: UNAVAILABLE };
  const result = await cancelBackgroundJob(slug, code);
  if (!result.ok) {
    const message = failureMessage(result, "cancelling a background job", "Only a queued job can be cancelled.");
    return { ok: false, message };
  }
  return { ok: true, data: result.data };
}

// Read only: the latest job of the request, or null when it has none yet. Never queues or changes anything.
export async function refreshJobAction(slug: string, code: string): Promise<JobResult<BackgroundJob | null>> {
  if (!(await featureEnabled("background_runs"))) return { ok: false, message: UNAVAILABLE };
  const result = await getBackgroundJob(slug, code);
  if (result.ok) return { ok: true, data: result.data };
  if (result.kind === "not_found") return { ok: true, data: null };
  return { ok: false, message: failureMessage(result, "reading the background job", "") };
}
