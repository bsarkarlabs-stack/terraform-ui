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
] as const;

// Event ids come from one increasing sequence in the database. An event is new only when its id is greater than the
// last id this page has handled, so a replay after a reconnect does not refresh the page twice for the same event.
export function isNewEvent(lastHandled: number, incoming: string): boolean {
  if (!/^\d{1,18}$/.test(incoming)) return false;
  return Number(incoming) > lastHandled;
}

// Project slugs are lower-case words with dashes. Anything else is refused before the API is called.
export const SLUG_PATTERN = /^[a-z0-9][a-z0-9-]{0,62}$/;
