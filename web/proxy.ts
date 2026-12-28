import { NextResponse, type NextRequest } from "next/server";
import { fetchResourceForm } from "@/lib/catalog-api";
import { projects, requests } from "@/lib/mock-data";

// Unknown ids and unavailable resource types get a real 404 status before any page streams.
// A notFound() inside a streamed page would still send HTTP 200 (soft 404), so the check happens here.
// Requests and projects: mock lists (until the backend step). Catalog: a fast lookup of the form in the API.
// If the API is not reachable, the request goes on, and the catalog page shows the "not reachable" message.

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

  // /requests/new is a real page. Any other id (with optional /diff or /plan) must be a known mock request.
  const requestMatch = /^\/requests\/([^/]+)(\/(diff|plan))?$/.exec(path);
  if (requestMatch && requestMatch[1] !== "new" && !requests.some((r) => r.id === requestMatch[1])) {
    return notFoundPage(
      "404: Request not found",
      "No mock request has this ID.",
      "/requests",
      "Back to change requests",
    );
  }

  // /projects/<id> and /projects/<id>/settings must name a known project.
  const projectMatch = /^\/projects\/([^/]+)(\/settings)?$/.exec(path);
  if (projectMatch && !projects.some((p) => p.id === projectMatch[1])) {
    return notFoundPage(
      "404: Project not found",
      "No project has this ID.",
      "/projects",
      "Back to projects",
    );
  }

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

  return NextResponse.next();
}

export const config = {
  matcher: ["/requests/:path*", "/projects/:path*", "/catalog/:path*"],
};
