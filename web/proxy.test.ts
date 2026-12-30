import { NextRequest } from "next/server";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import NotFound from "./app/not-found";
import { proxy } from "./proxy";

// Route-level checks for the request pages in proxy.ts. The API is replaced by a fake fetch: the default project is
// "alpha", "beta" is a second project the caller also sees, and each request code belongs to one project only.
const PROJECTS = [{ slug: "alpha" }, { slug: "beta" }];
const REQUESTS: Record<string, string[]> = {
  alpha: ["REQ-ALPHA-1"],
  beta: ["REQ-BETA-1"],
};
const ITEMS: Record<string, string[]> = {
  alpha: ["11111111-1111-4111-8111-11111111111a"],
  beta: ["22222222-2222-4222-8222-22222222222b"],
};
const ALPHA_ITEM = ITEMS.alpha[0];
const BETA_ITEM = ITEMS.beta[0];

type FetchCall = string;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function fakeApi(
  projects: { slug: string }[] | "unreachable" = PROJECTS,
  projectStatus: Record<string, number> = {},
): { calls: FetchCall[] } {
  const calls: FetchCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request) => {
      const url = String(input);
      calls.push(url);
      if (projects === "unreachable") throw new TypeError("fetch failed");
      if (url.endsWith("/api/v1/projects")) return json(projects);
      const requestMatch = /\/api\/v1\/projects\/([^/]+)\/requests\/([^/?]+)$/.exec(url);
      if (requestMatch) {
        const [, slug, code] = requestMatch;
        return REQUESTS[slug]?.includes(code) ? json({ code }) : json({ detail: "Not found" }, 404);
      }
      const inventoryMatch = /\/api\/v1\/projects\/([^/]+)\/inventory\/([^/?]+)$/.exec(url);
      if (inventoryMatch) {
        const [, slug, itemId] = inventoryMatch;
        return ITEMS[slug]?.includes(itemId) ? json({ id: itemId }) : json({ detail: "Not found" }, 404);
      }
      const projectMatch = /\/api\/v1\/projects\/([^/?]+)$/.exec(url);
      if (projectMatch) {
        const slug = decodeURIComponent(projectMatch[1]);
        const override = projectStatus[slug];
        if (override !== undefined) return json({ detail: "refused" }, override);
        const known = Array.isArray(projects) && projects.some((project) => project.slug === slug);
        return known ? json({ slug }) : json({ detail: "Not found" }, 404);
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

// A 404 answer is a rewrite to the not-found path in proxy.ts: status 404, no body of the proxy's own. Next renders
// app/not-found.tsx for that path inside the root layout. The target must be the bare path, with no query, so no
// request code or project name reaches the rendered page.
const NOT_FOUND_PATH = "/__not-found__";

function notFoundRewrite(response: Response): boolean {
  const target = response.headers.get("x-middleware-rewrite");
  if (response.status !== 404 || target === null) return false;
  const url = new URL(target);
  return url.pathname === NOT_FOUND_PATH && url.search === "";
}

// The markup of the app's not-found page, which the rewrite serves.
function renderedNotFound(): string {
  return renderToStaticMarkup(createElement(NotFound));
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
    expect(notFoundRewrite(response)).toBe(true);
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
    expect(notFoundRewrite(response)).toBe(true);
    expect(response.headers.get("x-middleware-rewrite")).not.toContain("REQ-BETA-1");
    expect(calls.some((url) => url.includes("/projects/beta/requests/"))).toBe(false);
  });

  it("returns a real 404 for an unknown request code with a project query", async () => {
    fakeApi();
    const response = await visit("/requests/req-nope-zz?project=alpha");
    expect(notFoundRewrite(response)).toBe(true);
  });

  it("returns a 404 when the request exists in another project than the query names", async () => {
    fakeApi();
    const response = await visit("/requests/REQ-BETA-1?project=alpha");
    expect(notFoundRewrite(response)).toBe(true);
    expect(response.headers.get("x-middleware-rewrite")).not.toContain("REQ-BETA-1");
  });

  it("lets a request through when the query names the project that owns it", async () => {
    fakeApi();
    const response = await visit("/requests/REQ-BETA-1?project=beta");
    expect(passedThrough(response)).toBe(true);
  });

  it("returns the 404 without calling the API for a project query that is not a slug", async () => {
    const { calls } = fakeApi();
    const response = await visit("/requests/REQ-ALPHA-1?project=Not_A_Slug");
    expect(notFoundRewrite(response)).toBe(true);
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

// DEF-07: an unknown project page and an unknown request with a project query rendered bare HTML with no app shell.
// Both now answer with the app's not-found page (app/not-found.tsx) inside the layout, status 404.
describe("not-found routes render the app's styled not-found page (DEF-07)", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("answers an unknown project page with the app's not-found page inside the layout", async () => {
    fakeApi();
    const response = await visit("/projects/nope");
    expect(response.status).toBe(404);
    expect(notFoundRewrite(response)).toBe(true);
    expect(response.headers.get("content-type")).toBeNull();
    expect(renderedNotFound()).toContain("Page not found");
  });

  it("lets a known project page and its settings page through", async () => {
    fakeApi();
    expect(passedThrough(await visit("/projects/alpha"))).toBe(true);
    expect(passedThrough(await visit("/projects/alpha/settings"))).toBe(true);
  });

  it("answers a forbidden project, and its settings, with the same 404 as an unknown project", async () => {
    fakeApi(PROJECTS, { alpha: 403 });
    expect(notFoundRewrite(await visit("/projects/alpha"))).toBe(true);
    expect(notFoundRewrite(await visit("/projects/alpha/settings"))).toBe(true);
  });

  it("lets the project page show its own message when the API answers 401 or cannot be reached", async () => {
    fakeApi(PROJECTS, { alpha: 401 });
    expect(passedThrough(await visit("/projects/alpha"))).toBe(true);
    fakeApi("unreachable");
    expect(passedThrough(await visit("/projects/alpha"))).toBe(true);
  });

  it("does not treat the create-project page as a project id", async () => {
    const { calls } = fakeApi();
    expect(passedThrough(await visit("/projects/new"))).toBe(true);
    expect(calls).toEqual([]);
  });

  it("answers an unknown request with a project query with the app's not-found page inside the layout", async () => {
    fakeApi();
    const response = await visit("/requests/req-nope-zz?project=sbe");
    expect(response.status).toBe(404);
    expect(notFoundRewrite(response)).toBe(true);
    expect(response.headers.get("content-type")).toBeNull();
    expect(renderedNotFound()).toContain("Page not found");
  });

  it("answers an unknown AWS resource type in the catalog with the same not-found page", async () => {
    fakeApi();
    const response = await visit("/catalog/aws_nope");
    expect(notFoundRewrite(response)).toBe(true);
  });

  it("keeps the rewrite target outside the proxy matcher, so the not-found page does not pass through the proxy again", async () => {
    fakeApi();
    const response = await visit("/projects/nope");
    const target = new URL(response.headers.get("x-middleware-rewrite") ?? "http://localhost/");
    expect(target.pathname.startsWith("/projects")).toBe(false);
    expect(target.pathname.startsWith("/requests")).toBe(false);
    expect(target.pathname.startsWith("/catalog")).toBe(false);
    expect(target.pathname.startsWith("/inventory")).toBe(false);
  });
});

// Merged from the senior-01 side. A malformed or traversal-shaped value on the project and catalog routes gets a 400
// before any API call. The request route keeps the 404 above: a code with a bad escape cannot be a request.
describe("proxy malformed percent-encoding on the project and catalog routes", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it.each(["/projects/%E0%A4", "/projects/%zz/settings", "/catalog/aws_%E0%A4", "/projects/%2e%2e%2fadmin"])(
    "%s gets a 400 and no API call, not a 500",
    async (path) => {
      const { calls } = fakeApi();
      const response = await visit(path);
      expect(response.status).toBe(400);
      expect(calls).toEqual([]);
    },
  );
});

// T-D04: a streamed inventory item page would answer HTTP 200 for notFound(). The proxy checks the item first.
describe("proxy inventory item pages", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("lets a known item through in the project that owns it", async () => {
    fakeApi();
    expect(passedThrough(await visit(`/inventory/${ALPHA_ITEM}?project=alpha`))).toBe(true);
  });

  it("returns a real 404 when the item belongs to another project", async () => {
    fakeApi();
    const response = await visit(`/inventory/${BETA_ITEM}?project=alpha`);
    expect(notFoundRewrite(response)).toBe(true);
    expect(response.headers.get("x-middleware-rewrite")).not.toContain(BETA_ITEM);
  });

  it("returns a real 404 for a malformed item id and does not call the inventory API", async () => {
    const { calls } = fakeApi();
    const response = await visit("/inventory/not-a-uuid?project=alpha");
    expect(notFoundRewrite(response)).toBe(true);
    expect(calls.some((url) => url.includes("/inventory/"))).toBe(false);
  });

  it("does not treat the inventory list as an item page", async () => {
    const { calls } = fakeApi();
    expect(passedThrough(await visit("/inventory?project=alpha"))).toBe(true);
    expect(calls).toEqual([]);
  });

  it("lets the page show its own message when the API cannot be reached", async () => {
    fakeApi("unreachable");
    expect(passedThrough(await visit(`/inventory/${ALPHA_ITEM}?project=alpha`))).toBe(true);
  });
});
