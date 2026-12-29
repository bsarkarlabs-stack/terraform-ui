import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { proxy } from "./proxy";

// Route-level checks for the request pages in proxy.ts. The API is replaced by a fake fetch: the default project is
// "alpha", "beta" is a second project the caller also sees, and each request code belongs to one project only.
const PROJECTS = [{ slug: "alpha" }, { slug: "beta" }];
const REQUESTS: Record<string, string[]> = {
  alpha: ["REQ-ALPHA-1"],
  beta: ["REQ-BETA-1"],
};

type FetchCall = string;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function fakeApi(projects: { slug: string }[] | "unreachable" = PROJECTS): { calls: FetchCall[] } {
  const calls: FetchCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request) => {
      const url = String(input);
      calls.push(url);
      if (projects === "unreachable") throw new TypeError("fetch failed");
      if (url.endsWith("/api/v1/projects")) return json(projects);
      const match = /\/api\/v1\/projects\/([^/]+)\/requests\/([^/?]+)$/.exec(url);
      if (match) {
        const [, slug, code] = match;
        return REQUESTS[slug]?.includes(code) ? json({ code }) : json({ detail: "Not found" }, 404);
      }
      return json({ detail: "Not found" }, 404);
    }),
  );
  return { calls };
}

async function visit(path: string): Promise<Response> {
  return proxy(new NextRequest(`http://localhost${path}`));
}

// NextResponse.next() (the request goes on to the page) carries this header and no error status.
function passedThrough(response: Response): boolean {
  return response.headers.get("x-middleware-next") === "1";
}

describe("proxy request pages", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns a real 404 for an unknown request code with no project query", async () => {
    fakeApi();
    const response = await visit("/requests/req-nope-zz");
    expect(response.status).toBe(404);
    expect(response.headers.get("content-type")).toContain("text/html");
    expect(await response.text()).toContain("404: Request not found");
  });

  it("lets a known request through with no project query", async () => {
    fakeApi();
    const response = await visit("/requests/REQ-ALPHA-1");
    expect(passedThrough(response)).toBe(true);
    expect(response.status).toBe(200);
  });

  it("checks the default project only, so a request from another project is a 404 and is not shown", async () => {
    const { calls } = fakeApi();
    const response = await visit("/requests/REQ-BETA-1");
    expect(response.status).toBe(404);
    const body = await response.text();
    expect(body).not.toContain("REQ-BETA-1");
    expect(calls.some((url) => url.includes("/projects/beta/requests/"))).toBe(false);
  });

  it("returns a real 404 for an unknown request code with a project query", async () => {
    fakeApi();
    const response = await visit("/requests/req-nope-zz?project=alpha");
    expect(response.status).toBe(404);
    expect(await response.text()).toContain('href="/requests?project=alpha"');
  });

  it("returns a 404 when the request exists in another project than the query names", async () => {
    fakeApi();
    const response = await visit("/requests/REQ-BETA-1?project=alpha");
    expect(response.status).toBe(404);
    expect(await response.text()).not.toContain("REQ-BETA-1");
  });

  it("lets a request through when the query names the project that owns it", async () => {
    fakeApi();
    const response = await visit("/requests/REQ-BETA-1?project=beta");
    expect(passedThrough(response)).toBe(true);
  });

  it("returns the 404 without calling the API for a project query that is not a slug", async () => {
    const { calls } = fakeApi();
    const response = await visit("/requests/REQ-ALPHA-1?project=Not_A_Slug");
    expect(response.status).toBe(404);
    expect(await response.text()).toContain('href="/requests"');
    expect(calls).toEqual([]);
  });

  it("returns the 404 for a request code with a malformed percent escape", async () => {
    fakeApi();
    const response = await visit("/requests/%E0%A4%A");
    expect(response.status).toBe(404);
  });

  it("lets the page show its own message when the caller has no visible project", async () => {
    const { calls } = fakeApi([]);
    const response = await visit("/requests/req-nope-zz");
    expect(passedThrough(response)).toBe(true);
    expect(calls.some((url) => url.includes("/requests/req-nope-zz"))).toBe(false);
  });

  it("lets the page show its own message when the API cannot be reached", async () => {
    fakeApi("unreachable");
    const response = await visit("/requests/req-nope-zz");
    expect(passedThrough(response)).toBe(true);
  });

  it("does not treat the new request form as a request code", async () => {
    const { calls } = fakeApi();
    const response = await visit("/requests/new");
    expect(passedThrough(response)).toBe(true);
    expect(calls).toEqual([]);
  });
});
