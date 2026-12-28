import { NextResponse, type NextRequest } from "next/server";
import { fetchResourceForm } from "@/lib/catalog-api";

// Unknown ids and unavailable resource types get a real 404 status before any page streams.
// A notFound() inside a streamed page would still send HTTP 200 (soft 404), so the check happens here.
// Catalog: a fast lookup of the form in the API. Requests and projects check their own ids in the page (notFound).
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

  // Request pages check their own id against the API and call notFound() before streaming (C4-4), so no check here.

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
  matcher: ["/catalog/:path*"],
};
