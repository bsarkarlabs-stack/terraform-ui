import { NextResponse, type NextRequest } from "next/server";
import { fetchResourceForm } from "@/lib/catalog-api";
import { requests } from "@/lib/mock-data";

// Unknown request IDs and unavailable resource types get a real 404 status before any page streams.
// A notFound() inside a streamed page would still send HTTP 200 (soft 404), so the check happens here.
// Requests: mock list (until D4/D5). Catalog: a fast lookup of the form in the API. If the API is not
// reachable, the request goes on, and the catalog page shows the "not reachable" message instead.

function notFoundPage(title: string, message: string, backHref: string, backLabel: string): NextResponse {
  return new NextResponse(
    `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex"><title>${title}</title></head>` +
      `<body style="font-family:system-ui;padding:32px"><h1>${title}</h1>` +
      `<p>${message} <a href="${backHref}">${backLabel}</a></p></body></html>`,
    { status: 404, headers: { "content-type": "text/html; charset=utf-8" } },
  );
}

export async function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;

  const requestMatch = /^\/requests\/([^/]+)$/.exec(path);
  if (requestMatch && !requests.some((r) => r.id === requestMatch[1])) {
    return notFoundPage(
      "404: Request not found",
      "No mock request has this ID.",
      "/requests",
      "Back to change requests",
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
  matcher: ["/requests/:path*", "/catalog/:path*"],
};
