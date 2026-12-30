// Live updates (C.6). The API names each SSE frame with its platform event type. The browser's EventSource only
// delivers named events to listeners registered for those names, so the list is kept here. A test checks it
// against EVENT_TYPES in api/app/db/schema.py, so the two cannot drift apart silently.
import { PROJECT_SLUG_PATTERN } from "./project-slug";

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

// The page remembers the ids it has handled, up to the last 200 (C6-5). Ids come from a database sequence, and a
// transaction can commit a lower id after a higher one, so the newest id alone is not enough: an event is new when
// its id has not been handled, whatever its position. A reconnect re-reads a window below the cursor, and the ids
// it sends again are dropped here.
export const HANDLED_ID_LIMIT = 200;

// A plain integer event id, or null for anything else (refused before it is used).
export function parseEventId(incoming: string): number | null {
  if (!/^\d{1,18}$/.test(incoming)) return null;
  return Number(incoming);
}

export function isNewEvent(handled: ReadonlySet<number>, incoming: string): boolean {
  const id = parseEventId(incoming);
  return id !== null && !handled.has(id);
}

// Records an id as handled and forgets the oldest ids beyond the limit. A Set keeps insertion order, so the first
// value is the oldest.
export function rememberHandled(handled: Set<number>, id: number): void {
  handled.add(id);
  while (handled.size > HANDLED_ID_LIMIT) {
    const oldest = handled.values().next().value;
    if (oldest === undefined) break;
    handled.delete(oldest);
  }
}

// Project slugs use the one portal rule (lib/project-slug.ts). Anything else is refused before the API is called.
export const SLUG_PATTERN = PROJECT_SLUG_PATTERN;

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

// The proxy's answers that a retry cannot change: a malformed project, no identity, no read access, and no such project
// for this caller (also a caller with no project at all). Anything else is an outage.
const REFUSED_STATUS: ReadonlySet<number> = new Set([400, 401, 403, 404]);
const ASK_TIMEOUT_MS = 10_000;

// Asks the proxy why a stream was closed, because EventSource does not show the status. Only the status is used: a
// stream that opens here is closed again at once.
export async function streamIsRefused(url: string, signal: AbortSignal): Promise<boolean> {
  try {
    const response = await fetch(url, {
      cache: "no-store",
      signal: AbortSignal.any([signal, AbortSignal.timeout(ASK_TIMEOUT_MS)]),
    });
    response.body?.cancel().catch(() => undefined);
    return REFUSED_STATUS.has(response.status);
  } catch {
    return false; // not reachable: an outage
  }
}

// The stream URL for a project. A new EventSource does not send Last-Event-ID, so the last handled id is passed in
// the query and the proxy forwards it. The API then replays every event after that id, so nothing is lost.
// With no project in the page URL the slug is null, and the proxy uses the default project the page shows.
export function streamUrl(slug: string | null, lastEventId: number): string {
  const params = new URLSearchParams();
  if (slug) params.set("project", slug);
  if (lastEventId > 0) params.set("last_event_id", String(lastEventId));
  const query = params.toString();
  return query ? `/api/events?${query}` : "/api/events";
}
