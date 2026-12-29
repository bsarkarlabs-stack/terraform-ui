// Live updates (C.6). The API names each SSE frame with its platform event type. The browser's EventSource only
// delivers named events to listeners registered for those names, so the list is kept here. A test checks it
// against EVENT_TYPES in api/app/db/schema.py, so the two cannot drift apart silently.

export const LIVE_EVENT_TYPES = [
  "request.created",
  "request.claimed",
  "request.progress",
  "request.diff_submitted",
  "request.released",
  "request.failed",
  "request.retry_queued",
  "job.created",
  "attempt.started",
  "attempt.finished",
  "lease.expired",
  "agent.connected",
  "agent.closed",
  "agent.lost",
  "inventory.updated",
] as const;

// Event ids come from one increasing sequence in the database. An event is new only when its id is greater than the
// last id this page has handled, so a replay after a reconnect does not refresh the page twice for the same event.
export function isNewEvent(lastHandled: number, incoming: string): boolean {
  if (!/^\d{1,18}$/.test(incoming)) return false;
  return Number(incoming) > lastHandled;
}

// Project slugs are lower-case words with dashes. Anything else is refused before the API is called.
export const SLUG_PATTERN = /^[a-z0-9][a-z0-9-]{0,62}$/;

// EventSource.readyState values (the browser constants, kept here so the decision can be tested without a browser).
export const READY_STATE_CONNECTING = 0;
export const READY_STATE_CLOSED = 2;

export const RECONNECT_BASE_MS = 1000;
export const RECONNECT_MAX_MS = 15000;

// Delay before the page opens a new stream after the browser gave up. It doubles on each attempt and is capped.
export function reconnectDelayMs(attempt: number): number {
  const exponent = Math.min(Math.max(attempt, 0), 10);
  return Math.min(RECONNECT_MAX_MS, RECONNECT_BASE_MS * 2 ** exponent);
}

export type ErrorDecision = { kind: "wait" } | { kind: "reopen"; delayMs: number };

// What the page does after an error on its stream. A browser that is still retrying (CONNECTING) is left alone. A
// stream the browser has given up on (CLOSED) is reopened by the page with a backoff. The proxy answers 503 while the
// API is down, and the browser does not retry a non-200 response, so without this the page would stay "off".
export function decideAfterError(readyState: number, attempt: number): ErrorDecision {
  if (readyState === READY_STATE_CLOSED) return { kind: "reopen", delayMs: reconnectDelayMs(attempt) };
  return { kind: "wait" };
}

// The stream URL for a project. A new EventSource does not send Last-Event-ID, so the last handled id is passed in
// the query and the proxy forwards it. The API then replays every event after that id, so nothing is lost.
export function streamUrl(slug: string, lastEventId: number): string {
  const params = new URLSearchParams({ project: slug });
  if (lastEventId > 0) params.set("last_event_id", String(lastEventId));
  return `/api/events?${params.toString()}`;
}
