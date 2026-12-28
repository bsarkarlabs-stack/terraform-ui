import { NextResponse, type NextRequest } from "next/server";
import { API_BASE } from "@/lib/api/client";
import { fetchResourceForm } from "@/lib/catalog-api";

// Unknown ids and unavailable resource types get a real 404 status before any page streams.
// A notFound() inside a streamed page would still send HTTP 200 (soft 404), so the check happens here.
// The API decides: a project or request the caller cannot see gets the same 404 as one that does not exist.
// If the API is not reachable, the request goes on, and the page shows its own "not reachable" message.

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

function notFoundPage(title: string, message: string, backHref: string, backLabel: string): NextResponse {
  return new NextResponse(
    `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex"><title>${title}</title></head>` +
      `<body style="font-family:system-ui;padding:32px"><main><h1>${title}</h1>` +
      `<p>${message} <a href="${backHref}">${backLabel}</a></p></main></body></html>`,
    { status: 404, headers: { "content-type": "text/html; charset=utf-8" } },
  );
}

export async function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;

  // Only AWS type names reach the API check. "/catalog/subnet" keeps its reviewed page and is not checked here.
  const catalogMatch = /^\/catalog\/(aws_[^/]+)$/.exec(path);
  if (catalogMatch) {
    const result = await fetchResourceForm(decodeURIComponent(catalogMatch[1]));
    if (!result.ok && (result.status === 403 || result.status === 404)) {
      return notFoundPage(
        "404: Resource type not available",
        "This resource type does not exist in the catalog or is not enabled for requests.",
        "/catalog",
        "Back to the catalog",
      );
    }
  }

  // Project pages: the project id in the path is its slug (C2-1). "/projects/new" is the create page.
  const projectMatch = /^\/projects\/([^/]+)(?:\/settings)?$/.exec(path);
  if (projectMatch && projectMatch[1] !== "new") {
    const status = await apiStatus(`/api/v1/projects/${encodeURIComponent(decodeURIComponent(projectMatch[1]))}`);
    if (status === 404 || status === 403) {
      return notFoundPage(
        "404: Project not found",
        "No project with this name is available to you.",
        "/projects",
        "Back to projects",
      );
    }
  }

  // Request pages need the project (query "project"); without it the page picks the default project itself.
  const requestMatch = /^\/requests\/([^/]+)(?:\/(?:diff|plan))?$/.exec(path);
  const projectSlug = request.nextUrl.searchParams.get("project");
  if (requestMatch && requestMatch[1] !== "new" && projectSlug && /^[a-z0-9][a-z0-9-]{0,62}$/.test(projectSlug)) {
    const code = encodeURIComponent(decodeURIComponent(requestMatch[1]));
    const status = await apiStatus(`/api/v1/projects/${encodeURIComponent(projectSlug)}/requests/${code}`);
    if (status === 404 || status === 403) {
      return notFoundPage(
        "404: Request not found",
        "No request with this code is available in this project.",
        `/requests?project=${encodeURIComponent(projectSlug)}`,
        "Back to requests",
      );
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/catalog/:path*", "/projects/:path*", "/requests/:path*"],
};
