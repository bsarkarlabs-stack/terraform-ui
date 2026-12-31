import { NextRequest } from "next/server";
import { createElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { getScriptNonceFromHeaders } from "next/dist/server/app-render/get-script-nonce-from-header";
import { proxy } from "../proxy";
import { CSP_HEADER } from "../lib/csp";
import RootLayout, { instant } from "./layout";

// CSP nonce fix (lib/csp.ts). The host cannot run Next's renderer without a production build, so these checks cover the
// three links the browser depends on: (1) the root layout waits for the request, so no static shell is prerendered;
// (2) the nonce proxy.ts puts on the request is the one Next reads when it nonces its scripts; (3) a script scanner that
// flags any <script> without that nonce, shown on a known-bad fixture (the d2483f6 defect) and a known-good one.

vi.mock("next/server", async (importOriginal) => {
  const actual = await importOriginal<typeof import("next/server")>();
  return { ...actual, connection: vi.fn(async () => undefined) };
});

// Returns every <script> open tag in the HTML that does not carry nonce="<nonce>".
function scriptTagsWithoutNonce(html: string, nonce: string): string[] {
  const tags = html.match(/<script(?=[\s>])[^>]*>/gi) ?? [];
  return tags.filter((tag) => !tag.includes(`nonce="${nonce}"`));
}

const NONCE = "AAAAAAAAAAAAAAAAAAAAAA==";

describe("root layout renders per request", () => {
  it("waits for the request with connection() before it returns the tree", async () => {
    const { connection } = await import("next/server");
    const pending = RootLayout({ children: createElement("p", null, "page"), params: Promise.resolve({}) });
    expect(connection).toHaveBeenCalledTimes(1);
    const tree = await pending;
    expect(tree).toBeTruthy();
  });

  it("exports instant = false, so the root segment may block and no static shell is prerendered", () => {
    expect(instant).toBe(false);
  });
});

describe("nonce reaches Next's script injection", () => {
  it("the request CSP that proxy.ts sets carries the same nonce as the response header", async () => {
    const response = await proxy(new NextRequest("http://localhost/"));
    const responseCsp = response.headers.get(CSP_HEADER) ?? "";
    const requestCsp = response.headers.get("x-middleware-request-content-security-policy") ?? "";
    const responseNonce = /'nonce-([^']+)'/.exec(responseCsp)?.[1];
    expect(responseNonce).toBeTruthy();
    expect(getScriptNonceFromHeaders({ "content-security-policy": requestCsp })).toBe(responseNonce);
  });
});

describe("script scanner for the nonce check", () => {
  // Shape of the d2483f6 defect: the bootstrap carries the nonce, the async chunk tags do not.
  const defectHtml =
    `<script nonce="${NONCE}">self.__next_f=[]</script>` +
    `<script src="/_next/static/chunks/a1.js" async=""></script>` +
    `<script src="/_next/static/chunks/b2.js" async=""></script>`;

  // Shape the fix must produce: every script, including the async chunks, carries the request's nonce.
  const fixedHtml =
    `<script nonce="${NONCE}">self.__next_f=[]</script>` +
    `<script nonce="${NONCE}" src="/_next/static/chunks/a1.js" async=""></script>` +
    `<script nonce="${NONCE}" src="/_next/static/chunks/b2.js" async=""></script>`;

  it("flags each async chunk tag that has no nonce (known-bad fixture)", () => {
    expect(scriptTagsWithoutNonce(defectHtml, NONCE)).toEqual([
      '<script src="/_next/static/chunks/a1.js" async="">',
      '<script src="/_next/static/chunks/b2.js" async="">',
    ]);
  });

  it("passes when every script tag carries the nonce (known-good fixture)", () => {
    expect(scriptTagsWithoutNonce(fixedHtml, NONCE)).toEqual([]);
  });

  it("flags a script that carries another request's nonce", () => {
    const stale = `<script nonce="BBBBBBBBBBBBBBBBBBBBBB==" src="/x.js"></script>`;
    expect(scriptTagsWithoutNonce(stale, NONCE)).toHaveLength(1);
  });

  it("does not count <scripts> look-alike tags as script elements", () => {
    expect(scriptTagsWithoutNonce("<scripts-list></scripts-list>", NONCE)).toEqual([]);
  });
});
