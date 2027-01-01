// Plan review and run calls (G04). Server-only.
// Two kinds of call live here:
// - getRunTimeline: the REAL read-only G03 route, GET /api/v1/projects/{slug}/runs/{operation_id}/timeline. It is
//   registered in app.main only once Laptop 1 wires the G02 approval path, so until then it answers 404 and the page
//   shows "not connected yet".
// - getRequestPlan, simulateRequestPlan, approveRequestPlan, rejectRequestPlan: the routes of api/app/routers/
//   approvals_api.py (G02, G04), behind plan_and_approval. Without a saved plan the read answers 404 and the page
//   shows "no plan yet".
// Only sanitized fields are typed here. No raw saved plan, state, secret or token value is ever part of these types.
// There is no retry call. G03 never retries a partial failure: release needs a new corrective plan and approval.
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
  // Why an earlier plan no longer applies (a new commit, an expired approval or a replaced plan). Null when current.
  stale_reason: string | null;
  expires_at: string | null;
  simulated: boolean;
  // The G03 operation id (32 lowercase hex characters) of the apply for this plan, or null before any apply.
  operation_id: string | null;
};

// G03 timeline, mirrored from api/app/routers/runs_api.py. Statuses and events are fixed strings from the service.
export type TimelineEvent = {
  seq: number;
  event: string;
  status: string;
  reason: string | null;
  run_id: number | null;
  summary: Record<string, number> | null;
};

export type TimelineOut = {
  operation_id: string;
  status: string;
  simulated: true;
  events: TimelineEvent[];
};

const OPERATION_ID = /^[0-9a-f]{32}$/;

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

// GET: read-only G03 timeline of one operation. Refused before any call unless the id has the G03 shape.
export function getRunTimeline(slug: string, operationId: string): Promise<ApiResult<TimelineOut>> {
  if (!OPERATION_ID.test(operationId)) return Promise.resolve({ ok: false, kind: "not_found" });
  return safe(() => apiGet<TimelineOut>(`/api/v1/projects/${segment(slug)}/runs/${segment(operationId)}/timeline`));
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
// Runs the SIMULATED plan for the newest commit (G04). Nothing is applied. A retry returns the same plan.
export function simulateRequestPlan(slug: string, code: string): Promise<ApiResult<PlanOut>> {
  return safe(() => apiPost<PlanOut>(`${requestBase(slug, code)}/plan/simulate`, {}));
}

export function rejectRequestPlan(slug: string, code: string, planId: string, reason: string): Promise<ApiResult<PlanOut>> {
  return safe(() => apiPost<PlanOut>(`${requestBase(slug, code)}/plan/reject`, { plan_id: planId, reason }));
}
