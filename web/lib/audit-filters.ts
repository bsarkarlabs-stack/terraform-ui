// Audit filters (C7-3). The outcome values are the stored ones (allowed, denied, error), as the API writes them
// (AUDIT_OUTCOMES in api/app/db/schema.py). Each filter is checked here before it is sent, and the API checks it again.

export const AUDIT_OUTCOMES = ["allowed", "denied", "error"] as const;
export type AuditOutcome = (typeof AUDIT_OUTCOMES)[number];

export type AuditFilters = {
  outcome?: AuditOutcome;
  action?: string; // exact action name, for example access.denied (API limit: 64 characters)
  requestCode?: string; // request code, for example req-0101 (API limit: 32 characters)
  since?: string; // ISO date-time, start of the day in the From date (inclusive)
  until?: string; // ISO date-time, end of the day in the To date (inclusive)
};

const ACTION_PATTERN = /^[a-z][a-z0-9_.]{0,63}$/;
const REQUEST_CODE_PATTERN = /^req-[a-z0-9-]{1,28}$/;

// A calendar date written as YYYY-MM-DD that really exists (2026-02-30 is refused).
export function isCalendarDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

export type AuditFilterInput = {
  outcome?: string | null;
  action?: string | null;
  request?: string | null;
  from?: string | null;
  to?: string | null;
};

// Reads the filter values from the page query. A value that is not valid is dropped, never sent to the API.
export function parseAuditFilters(input: AuditFilterInput): AuditFilters {
  const filters: AuditFilters = {};
  const outcome = AUDIT_OUTCOMES.find((value) => value === input.outcome);
  if (outcome) filters.outcome = outcome;
  const action = (input.action ?? "").trim();
  if (ACTION_PATTERN.test(action)) filters.action = action;
  const request = (input.request ?? "").trim();
  if (REQUEST_CODE_PATTERN.test(request)) filters.requestCode = request;
  if (input.from && isCalendarDate(input.from)) filters.since = `${input.from}T00:00:00.000Z`;
  if (input.to && isCalendarDate(input.to)) filters.until = `${input.to}T23:59:59.999Z`;
  return filters;
}

// The query string keys the API reads (action, outcome, request_code, since, until).
export function auditFilterParams(filters: AuditFilters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.outcome) params.set("outcome", filters.outcome);
  if (filters.action) params.set("action", filters.action);
  if (filters.requestCode) params.set("request_code", filters.requestCode);
  if (filters.since) params.set("since", filters.since);
  if (filters.until) params.set("until", filters.until);
  return params;
}
