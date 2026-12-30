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
  // the query (last_event_id, see streamUrl). Only digits are forwarded either way.
  const lastEventId = request.headers.get("last-event-id") ?? url.searchParams.get("last_event_id");
  if (lastEventId && /^\d{1,18}$/.test(lastEventId)) headers["last-event-id"] = lastEventId;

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
  return new Response(upstream.body, {
    status: 200,
    headers: {
      "content-type": "text/event-stream; charset=utf-8",
      "cache-control": "no-cache, no-transform",
      "x-accel-buffering": "no",
    },
  });
}
