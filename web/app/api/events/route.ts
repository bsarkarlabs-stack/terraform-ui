// SSE proxy for live updates (C.6). The browser connects here, and this route relays the project's event stream
// from the platform API. Access is decided by the API (require_project), so a project the user cannot see gets the
// same 404 here. Nothing is cached, and the upstream connection closes when the browser goes away.
import { API_BASE } from "@/lib/api/client";
import { SLUG_PATTERN } from "@/lib/live-events";
import { resolveProject } from "@/lib/project-session";

// A new Response for each answer: a body can be read only once, and an outage makes the page ask again and again.
function unavailable(): Response {
  return new Response("The live update service is not reachable.", {
    status: 503,
    headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
  });
}

// Next.js sends the response headers only with the first body chunk (next/dist/server/pipe-readable.js). The API sends
// no frame until an event exists, or its 15 s keep-alive, so the browser would stay "connecting" until then. An SSE
// comment (a line that starts with a colon) has no event and no id: EventSource ignores it, and it opens the stream at once.
const OPENING_COMMENT = new TextEncoder().encode(": stream open\n\n");

function withOpeningComment(body: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;
  return new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(OPENING_COMMENT);
    },
    async pull(controller) {
      if (reader === undefined) reader = body.getReader();
      const { done, value } = await reader.read();
      if (done) controller.close();
      else controller.enqueue(value);
    },
    // The browser went away: stop the upstream stream too, through the reader that holds it (the body is locked).
    cancel(reason) {
      return reader === undefined ? body.cancel(reason) : reader.cancel(reason);
    },
  });
}

export async function GET(request: Request): Promise<Response> {
  const url = new URL(request.url);
  let slug = url.searchParams.get("project") ?? "";
  if (slug === "") {
    // A page opened without a project shows the caller's default project, so its stream is that project's stream.
    const resolved = await resolveProject(undefined);
    if (resolved.kind === "unavailable") return unavailable();
    if (resolved.kind !== "ok") return new Response(null, { status: 404, headers: { "cache-control": "no-store" } });
    slug = resolved.project.slug;
  }
  if (!SLUG_PATTERN.test(slug)) {
    return new Response("Choose a project first.", {
      status: 400,
      headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
    });
  }

  const headers: Record<string, string> = { accept: "text/event-stream" };
  // A reconnect by the browser sends the header. A page that opens a new stream after an outage passes the same id in
  // the query (last_event_id, see streamUrl). An empty value means no cursor. A value that is present but not digits
  // is refused with 400 (D-040): it is never dropped, because a stream without a cursor replays from the start.
  // An empty header does not hide a non-empty query value: the first non-empty source wins.
  const headerId = request.headers.get("last-event-id") ?? "";
  const lastEventId = headerId !== "" ? headerId : (url.searchParams.get("last_event_id") ?? "");
  if (lastEventId !== "") {
    if (!/^\d{1,18}$/.test(lastEventId)) {
      return new Response("Last-Event-ID must be a non-negative integer.", {
        status: 400,
        headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
      });
    }
    headers["last-event-id"] = lastEventId;
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${API_BASE}/api/v1/projects/${encodeURIComponent(slug)}/events/stream`, {
      headers,
      cache: "no-store",
      signal: request.signal,
    });
  } catch {
    return unavailable();
  }
  if (!upstream.ok || !upstream.body) {
    // Pass the refusal through as a status only. The API's text is not sent to the browser.
    const status = upstream.status === 404 || upstream.status === 403 || upstream.status === 401 ? upstream.status : 503;
    return new Response(null, { status, headers: { "cache-control": "no-store" } });
  }
  return new Response(withOpeningComment(upstream.body), {
    status: 200,
    headers: {
      "content-type": "text/event-stream; charset=utf-8",
      "cache-control": "no-cache, no-transform",
      "x-accel-buffering": "no",
    },
  });
}
