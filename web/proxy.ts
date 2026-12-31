import { NextResponse, type NextRequest } from "next/server";
import { API_BASE, segment } from "./lib/api/client";
import { listProjects } from "./lib/api/projects";
import { fetchResourceForm } from "./lib/catalog-api";
import {
  CSP_HEADER,
  NONCE_REQUEST_HEADER,
  buildContentSecurityPolicy,
  createNonce,
  cspHeaderFor,
  cspModeFromEnv,
  isDevelopmentBuild,
} from "./lib/csp";

// Unknown ids and unavailable resource types get a real 404 status before any page streams.
// A notFound() inside a streamed page would still send HTTP 200 (soft 404), so the check happens here.
// The API decides: a project, request or inventory item the caller cannot see gets the same 404 as one that does not exist.
// If the API is not reachable, the request goes on, and the page shows its own "not reachable" message.
// Every response that passes this proxy also gets a per-request Content-Security-Policy (lib/csp.ts, T-SI-15).

const INVENTORY_ITEM_ID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const PROJECT_SLUG = /^[a-z0-9][a-z0-9-]{0,62}$/;

// Returns the API status for a read, or null when the API cannot be reached within the time limit.
async function apiStatus(path: string): Promise<number | null> {
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    return response.status;
  } catch {
    return null;
  }
}

// The URL path is still percent-encoded here. Returns the decoded value when it is a safe path segment,
// or null when the encoding is malformed (decodeURIComponent would throw) or the value could leave its prefix.
function safeSegment(raw: string): string | null {
  let decoded: string;
  try {
    decoded = decodeURIComponent(raw);
  } catch {
    return null;
  }
  try {
    segment(decoded);
  } catch {
    return null;
  }
  return decoded;
}

// The project a request page uses when its URL has no project query: the first project the caller can see, the
// same choice resolveProject makes in the page. Null when the caller has no visible project or the API is not
// reachable. In both cases the page shows its own message.
async function defaultProjectSlug(): Promise<string | null> {
  const listed = await listProjects();
  if (!listed.ok || listed.data.length === 0) return null;
  return listed.data[0].slug;
}

// A 404 answer is a rewrite to a path that no page serves. Next then renders the app's own not-found page
// (app/not-found.tsx) inside the root layout, with the shell and HTTP 404. The proxy writes no HTML of its own: a bare
// body has no shell, which was the defect. The rewrite target matches no check below, so passing through it again is
// harmless even if Next ever ran the proxy on it.
const NOT_FOUND_PATH = "/__not-found__";

// What the checks decided for one request. "next" lets the request go on to the page, "not-found" rewrites it to the
// not-found page with status 404, and "bad-request" answers 400 with no page at all.
type Decision = "next" | "not-found" | "bad-request";

async function decide(request: NextRequest): Promise<Decision> {
  const path = request.nextUrl.pathname;

  // Only AWS type names reach the API check. "/catalog/subnet" keeps its reviewed page and is not checked here.
  const catalogMatch = /^\/catalog\/(aws_[^/]+)$/.exec(path);
  if (catalogMatch) {
    const typeName = safeSegment(catalogMatch[1]);
    if (typeName === null) return "bad-request";
    const result = await fetchResourceForm(typeName);
    if (!result.ok && (result.status === 403 || result.status === 404)) return "not-found";
  }

  // Project pages: the project id in the path is its slug (C2-1). "/projects/new" is the create page.
  const projectMatch = /^\/projects\/([^/]+)(?:\/settings)?$/.exec(path);
  if (projectMatch && projectMatch[1] !== "new") {
    const slug = safeSegment(projectMatch[1]);
    if (slug === null) return "bad-request";
    const status = await apiStatus(`/api/v1/projects/${segment(slug)}`);
    if (status === 404 || status === 403) return "not-found";
  }

  // Request pages: the request is checked in the project from the query "project", or, without the query, in the
  // default project the page itself would use. A query that is not a project slug names no project, so the request
  // cannot be in it and it gets the same 404.
  const requestMatch = /^\/requests\/([^/]+)(?:\/(?:diff|plan))?$/.exec(path);
  if (requestMatch && requestMatch[1] !== "new") {
    let code: string;
    try {
      code = encodeURIComponent(decodeURIComponent(requestMatch[1]));
    } catch {
      return "not-found"; // a code with a malformed percent escape cannot be a request
    }
    const projectParam = request.nextUrl.searchParams.get("project");
    if (projectParam && !PROJECT_SLUG.test(projectParam)) return "not-found";
    const projectSlug = projectParam ? projectParam : await defaultProjectSlug();
    if (projectSlug) {
      const status = await apiStatus(`/api/v1/projects/${encodeURIComponent(projectSlug)}/requests/${code}`);
      if (status === 404 || status === 403) return "not-found";
    }
  }

  // Inventory item pages: same project rule as a request page. A malformed id, a foreign item and an unknown item
  // all get the same 404. The list page "/inventory" is not an item and is not checked here.
  const inventoryMatch = /^\/inventory\/([^/]+)$/.exec(path);
  if (inventoryMatch) {
    let itemId: string;
    try {
      itemId = decodeURIComponent(inventoryMatch[1]);
    } catch {
      return "not-found";
    }
    if (!INVENTORY_ITEM_ID.test(itemId)) return "not-found";
    const projectParam = request.nextUrl.searchParams.get("project");
    if (projectParam && !PROJECT_SLUG.test(projectParam)) return "not-found";
    const projectSlug = projectParam ? projectParam : await defaultProjectSlug();
    if (projectSlug) {
      const status = await apiStatus(
        `/api/v1/projects/${encodeURIComponent(projectSlug)}/inventory/${encodeURIComponent(itemId)}`,
      );
      if (status === 404 || status === 403 || status === 422) return "not-found";
    }
  }

  return "next";
}

// A new response for each answer, with the same CSP on all of them. The nonce is also passed to the page in the
// request headers, so Next.js can put it on its own scripts and styles.
export async function proxy(request: NextRequest): Promise<NextResponse> {
  const nonce = createNonce();
  const csp = buildContentSecurityPolicy({ nonce, development: isDevelopmentBuild() });
  // WEB_CSP_MODE selects the response header name only. The policy text, and the request header Next reads the nonce
  // from, are the same in both modes.
  const policyHeader = cspHeaderFor(cspModeFromEnv(process.env.WEB_CSP_MODE));
  const decision = await decide(request);

  if (decision === "bad-request") {
    const response = new NextResponse("400: Bad request", {
      status: 400,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
    response.headers.set(policyHeader, csp);
    return response;
  }

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set(NONCE_REQUEST_HEADER, nonce);
  requestHeaders.set(CSP_HEADER, csp);

  const response =
    decision === "not-found"
      ? NextResponse.rewrite(new URL(NOT_FOUND_PATH, request.url), {
          status: 404,
          request: { headers: requestHeaders },
        })
      : NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set(policyHeader, csp);
  return response;
}

// Every page and route handler passes the proxy, so each gets the CSP. Build assets under /_next/static and image
// optimisation skip it; next.config.ts gives the static assets their own header. Prefetch requests are not excluded,
// because the not-found checks must run for them as well.
export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
