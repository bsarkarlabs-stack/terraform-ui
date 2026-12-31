// Plan review and run calls (G04). Server-only.
// CONTRACT PENDING: G02 (saved plan, approval, rejection) and G03 (simulated apply, runs, retry). No route for these
// exists in api/app/routers yet, and docs hold no route list for them. The paths below are PROVISIONAL. Confirm them
// against the FastAPI OpenAPI document when the API ships them. Until then each call answers 404 or 501, and the page
// shows "not connected yet". Nothing here invents a result.
// Only sanitized fields are typed here. No raw saved plan, state, secret or token value is ever part of these types.
import { apiGet, apiPost, segment, type ApiResult } from "./client";

export type PlanCounts = { create: number; update: number; replace: number; destroy: number };

export type PlanState = "awaiting_approval" | "approved" | "rejected" | "stale" | "expired";

export type PlanOut = {
  id: string;
  state: PlanState;
  target_key: string;
  // The exact source commit the plan was made from, and the protected workflow ref that ran it.
  source_commit: string;
  workflow_ref: string;
  counts: PlanCounts;
  requested_by: string;
  approved_by: string | null;
  rejected_by: string | null;
  rejection_reason: string | null;
  // Why an earlier plan no longer applies (a new commit, an expired approval or a replaced artifact). Null when current.
  stale_reason: string | null;
  expires_at: string | null;
  simulated: boolean;
  run_id: string | null;
};

export type RunState = "queued" | "running" | "succeeded" | "failed" | "partially_failed";

export type RunOut = {
  id: string;
  state: RunState;
  plan_id: string;
  target_key: string;
  attempt: number;
  started_at: string | null;
  finished_at: string | null;
  // Sanitized summary text from the run. Never the raw apply output.
  summary: string | null;
  simulated: boolean;
};

function safe<T>(build: () => Promise<ApiResult<T>>): Promise<ApiResult<T>> {
  try {
    return build();
  } catch {
    // An unsafe path segment names no plan or run: not found, with no call.
    return Promise.resolve({ ok: false, kind: "not_found" });
  }
}

function requestBase(slug: string, code: string): string {
  return `/api/v1/projects/${segment(slug)}/requests/${segment(code)}`;
}

// GET: the saved plan of a request (PROVISIONAL, G02).
export function getRequestPlan(slug: string, code: string): Promise<ApiResult<PlanOut>> {
  return safe(() => apiGet<PlanOut>(`${requestBase(slug, code)}/plan`));
}

// POST: approve one plan. The API binds the approval to the plan id, the requester, the target and the commit (PROVISIONAL, G02).
export function approveRequestPlan(
  slug: string,
  code: string,
  planId: string,
  idempotencyKey: string,
): Promise<ApiResult<PlanOut>> {
  return safe(() =>
    apiPost<PlanOut>(`${requestBase(slug, code)}/plan/approve`, { plan_id: planId }, { "Idempotency-Key": idempotencyKey }),
  );
}

// POST: reject one plan with a reason (PROVISIONAL, G02).
export function rejectRequestPlan(slug: string, code: string, planId: string, reason: string): Promise<ApiResult<PlanOut>> {
  return safe(() => apiPost<PlanOut>(`${requestBase(slug, code)}/plan/reject`, { plan_id: planId, reason }));
}

// GET: one simulated run (PROVISIONAL, G03).
export function getRequestRun(slug: string, code: string, runId: string): Promise<ApiResult<RunOut>> {
  return safe(() => apiGet<RunOut>(`${requestBase(slug, code)}/runs/${segment(runId)}`));
}

// POST: retry a failed run. The API refuses a retry of a run that is not failed, and never retries blindly (PROVISIONAL, G03).
export function retryRequestRun(
  slug: string,
  code: string,
  runId: string,
  idempotencyKey: string,
): Promise<ApiResult<RunOut>> {
  return safe(() =>
    apiPost<RunOut>(`${requestBase(slug, code)}/runs/${segment(runId)}/retry`, {}, { "Idempotency-Key": idempotencyKey }),
  );
}
