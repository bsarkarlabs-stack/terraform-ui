import { NextResponse, type NextRequest } from "next/server";
import { requests } from "@/lib/mock-data";

// Mock phase only: unknown request IDs get a real 404 status before any page streams (soft 404 fix).
// Once the API exists, this check should call a fast existence lookup instead of the mock list.
export function proxy(request: NextRequest) {
  const match = /^\/requests\/([^/]+)$/.exec(request.nextUrl.pathname);
  if (match && !requests.some((r) => r.id === match[1])) {
    return new NextResponse(
      `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex"><title>404: Request not found</title></head>` +
        `<body style="font-family:system-ui;padding:32px"><h1>404: Request not found</h1>` +
        `<p>No mock request has this ID. <a href="/requests">Back to change requests</a></p></body></html>`,
      { status: 404, headers: { "content-type": "text/html; charset=utf-8" } },
    );
  }
  return NextResponse.next();
}

export const config = {
  matcher: "/requests/:path*",
};
