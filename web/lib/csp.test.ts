import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import nextConfig from "../next.config";
import { proxy } from "../proxy";
import {
  CSP_HEADER,
  CSP_REPORT_ONLY_HEADER,
  buildContentSecurityPolicy,
  createNonce,
  cspModeFromEnv,
  STATIC_ASSET_CSP,
} from "./csp";

// T-SI-15 unit checks: the Content-Security-Policy string per environment, the per-request nonce, the header on every
// proxy outcome (page, redirect-free pass, 404 rewrite, 400), and the static-asset header in next.config.ts.

const NONCE = "AAAAAAAAAAAAAAAAAAAAAA==";

function directives(policy: string): Map<string, string[]> {
  const map = new Map<string, string[]>();
  for (const part of policy.split(";")) {
    const [name, ...sources] = part.trim().split(/\s+/);
    if (name) map.set(name, sources);
  }
  return map;
}

describe("buildContentSecurityPolicy (production)", () => {
  const policy = buildContentSecurityPolicy({ nonce: NONCE, development: false });
  const d = directives(policy);

  it("has no unsafe-eval", () => {
    expect(policy).not.toContain("unsafe-eval");
  });

  it("allows scripts only with the nonce and strict-dynamic, never unsafe-inline", () => {
    expect(d.get("script-src")).toEqual(["'self'", `'nonce-${NONCE}'`, "'strict-dynamic'"]);
  });

  it("allows <style> elements only with the nonce", () => {
    expect(d.get("style-src")).toEqual(["'self'", `'nonce-${NONCE}'`]);
  });

  it("makes the style attribute the only inline style exception", () => {
    expect(d.get("style-src-attr")).toEqual(["'unsafe-inline'"]);
    expect(d.has("style-src-elem")).toBe(false);
  });

  it("forbids framing on every response", () => {
    expect(d.get("frame-ancestors")).toEqual(["'none'"]);
  });

  it("keeps every browser call on the same origin", () => {
    expect(d.get("connect-src")).toEqual(["'self'"]);
    expect(d.get("form-action")).toEqual(["'self'"]);
    expect(d.get("default-src")).toEqual(["'self'"]);
  });

  it("blocks plugins and base-uri changes", () => {
    expect(d.get("object-src")).toEqual(["'none'"]);
    expect(d.get("base-uri")).toEqual(["'self'"]);
  });

  it("does not upgrade subresources, because the local stack serves plain http", () => {
    expect(policy).not.toContain("upgrade-insecure-requests");
  });

  it("has no websocket source in production", () => {
    expect(policy).not.toContain("ws:");
  });
});

describe("buildContentSecurityPolicy (development)", () => {
  const policy = buildContentSecurityPolicy({ nonce: NONCE, development: true });
  const d = directives(policy);

  it("adds unsafe-eval to scripts, because React uses eval for debug stacks in development", () => {
    expect(d.get("script-src")).toContain("'unsafe-eval'");
  });

  it("adds ws: to connect-src for the hot-reload socket", () => {
    expect(d.get("connect-src")).toEqual(["'self'", "ws:"]);
  });

  it("differs from production only in those two places", () => {
    const production = directives(buildContentSecurityPolicy({ nonce: NONCE, development: false }));
    const changed = [...d.keys()].filter((name) => production.get(name)?.join(" ") !== d.get(name)?.join(" "));
    expect(changed.sort()).toEqual(["connect-src", "script-src"]);
    expect(d.get("script-src")?.filter((source) => source !== "'unsafe-eval'")).toEqual(
      production.get("script-src"),
    );
  });

  it("keeps the frame and inline script rules in development too", () => {
    expect(d.get("frame-ancestors")).toEqual(["'none'"]);
    expect(d.get("script-src")).not.toContain("'unsafe-inline'");
  });
});

describe("buildContentSecurityPolicy input checks", () => {
  it("refuses a nonce that is not 16 base64 bytes, so a bad value never reaches a header", () => {
    expect(() => buildContentSecurityPolicy({ nonce: "x; script-src 'unsafe-inline'", development: false })).toThrow();
    expect(() => buildContentSecurityPolicy({ nonce: "", development: false })).toThrow();
  });
});

describe("createNonce", () => {
  it("is base64 of 16 bytes", () => {
    const nonce = createNonce();
    expect(nonce).toMatch(/^[A-Za-z0-9+/]{22}==$/);
    expect(Buffer.from(nonce, "base64")).toHaveLength(16);
  });

  it("is different for each call", () => {
    const nonces = new Set(Array.from({ length: 1000 }, () => createNonce()));
    expect(nonces.size).toBe(1000);
  });
});

// The proxy's own response. The nonce reaches the page as a request header (x-middleware-request-*), and the same
// policy string is the response header.
type Visit = { status: number; csp: string | null; nonce: string | null; rewrite: string | null; next: boolean };

const PROJECTS = [{ slug: "alpha" }];

function stubApi(): void {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL | Request) => {
      const url = String(input);
      if (url.endsWith("/api/v1/projects")) return new Response(JSON.stringify(PROJECTS), { status: 200 });
      if (url.endsWith("/api/v1/projects/alpha")) return new Response(JSON.stringify({ slug: "alpha" }), { status: 200 });
      return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
    }),
  );
}

async function visit(path: string): Promise<Visit> {
  const response = await proxy(new NextRequest(`http://localhost${path}`));
  return {
    status: response.status,
    csp: response.headers.get(CSP_HEADER),
    nonce: response.headers.get("x-middleware-request-x-nonce"),
    rewrite: response.headers.get("x-middleware-rewrite"),
    next: response.headers.get("x-middleware-next") === "1",
  };
}

function nonceIn(csp: string | null): string | null {
  const match = /'nonce-([^']+)'/.exec(csp ?? "");
  return match ? match[1] : null;
}

describe("proxy sets the Content-Security-Policy on every outcome", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    stubApi();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it.each([
    "/",
    "/api/events?project=alpha",
    "/requests/new?project=alpha",
    "/accounts",
    "/projects/alpha",
    "/inventory",
  ])("%s gets the policy and passes through", async (path) => {
    const result = await visit(path);
    expect(result.csp).toBeTruthy();
    expect(result.csp).toContain("frame-ancestors 'none'");
    expect(result.csp).not.toContain("unsafe-eval");
    expect(result.next).toBe(true);
    expect(result.status).toBe(200);
  });

  it("gives the not-found rewrite the policy too, with status 404", async () => {
    const result = await visit("/projects/nope");
    expect(result.status).toBe(404);
    expect(result.rewrite).toContain("/__not-found__");
    expect(result.csp).toContain("frame-ancestors 'none'");
  });

  it("gives the 400 answer the policy too", async () => {
    const result = await visit("/projects/%E0%A4");
    expect(result.status).toBe(400);
    expect(result.csp).toContain("frame-ancestors 'none'");
  });

  it("passes the same nonce to the page as the one in the response header", async () => {
    const result = await visit("/");
    expect(result.nonce).toBeTruthy();
    expect(nonceIn(result.csp)).toBe(result.nonce);
  });

  it("uses a different nonce for each request", async () => {
    const first = await visit("/");
    const second = await visit("/");
    expect(first.nonce).not.toBe(second.nonce);
    expect(nonceIn(first.csp)).not.toBe(nonceIn(second.csp));
  });

  it("keeps the nonce on the not-found rewrite as well", async () => {
    const result = await visit("/projects/nope");
    expect(result.nonce).toBeTruthy();
    expect(nonceIn(result.csp)).toBe(result.nonce);
  });

  it("uses the development policy with unsafe-eval only when the build is a development build", async () => {
    vi.stubEnv("NODE_ENV", "development");
    const result = await visit("/");
    expect(result.csp).toContain("'unsafe-eval'");
    expect(result.csp).toContain("ws:");
  });

  it("uses the production policy outside development", async () => {
    vi.stubEnv("NODE_ENV", "production");
    const result = await visit("/");
    expect(result.csp).not.toContain("unsafe-eval");
  });
});

describe("next.config headers", () => {
  it("keeps the baseline headers on every path", async () => {
    const headers = (await nextConfig.headers?.()) ?? [];
    const base = headers.find((entry) => entry.source === "/:path*");
    const names = base?.headers.map((header) => header.key) ?? [];
    expect(names).toEqual([
      "X-Content-Type-Options",
      "X-Frame-Options",
      "Referrer-Policy",
      "Permissions-Policy",
    ]);
  });

  it("gives the build assets a policy that forbids everything and frames", async () => {
    const headers = (await nextConfig.headers?.()) ?? [];
    const assets = headers.find((entry) => entry.source === "/_next/static/:path*");
    expect(assets?.headers).toEqual([{ key: CSP_HEADER, value: STATIC_ASSET_CSP }]);
    expect(STATIC_ASSET_CSP).toBe("default-src 'none'; frame-ancestors 'none'");
  });

  it("has no unsafe-eval in any configured header", async () => {
    const headers = (await nextConfig.headers?.()) ?? [];
    expect(JSON.stringify(headers)).not.toContain("unsafe-eval");
  });
});

describe("proxy matcher", () => {
  it("covers pages and route handlers, and skips build assets and image optimisation", async () => {
    const { config } = await import("../proxy");
    const [pattern] = config.matcher;
    const regex = new RegExp(`^${pattern}$`);
    expect(regex.test("/")).toBe(true);
    expect(regex.test("/api/events")).toBe(true);
    expect(regex.test("/projects/alpha")).toBe(true);
    expect(regex.test("/_next/static/chunks/main.js")).toBe(false);
    expect(regex.test("/_next/image?url=x")).toBe(false);
    expect(regex.test("/favicon.ico")).toBe(false);
  });
});

describe("WEB_CSP_MODE (strict by default)", () => {
  it("is enforce when the variable is unset, empty or not exactly report-only", () => {
    expect(cspModeFromEnv(undefined)).toBe("enforce");
    expect(cspModeFromEnv("")).toBe("enforce");
    expect(cspModeFromEnv("Report-Only")).toBe("enforce");
    expect(cspModeFromEnv("off")).toBe("enforce");
    expect(cspModeFromEnv("report-only ")).toBe("enforce");
  });

  it("is report-only only for the exact value", () => {
    expect(cspModeFromEnv("report-only")).toBe("report-only");
  });

  it("sends the enforcing header by default, and never the report-only one", async () => {
    vi.stubEnv("WEB_CSP_MODE", "");
    const result = await visit("/");
    expect(result.csp).toContain("script-src 'self'");
    const response = await proxy(new NextRequest("http://localhost/"));
    expect(response.headers.get(CSP_REPORT_ONLY_HEADER)).toBeNull();
  });

  it("sends the same policy as report-only when the mode is report-only, and no enforcing header", async () => {
    vi.stubEnv("WEB_CSP_MODE", "report-only");
    const response = await proxy(new NextRequest("http://localhost/"));
    expect(response.headers.get(CSP_HEADER)).toBeNull();
    const reportOnly = response.headers.get(CSP_REPORT_ONLY_HEADER) ?? "";
    expect(reportOnly).toContain("script-src 'self'");
    expect(directives(reportOnly).get("script-src")).not.toContain("'unsafe-inline'");
    expect(reportOnly).not.toContain("unsafe-eval");
  });

  it("keeps the nonce in the report-only policy and on the request the nonce is read from", async () => {
    vi.stubEnv("WEB_CSP_MODE", "report-only");
    const response = await proxy(new NextRequest("http://localhost/"));
    const reportOnly = response.headers.get(CSP_REPORT_ONLY_HEADER);
    expect(nonceIn(reportOnly)).toBeTruthy();
    expect(response.headers.get("x-middleware-request-x-nonce")).toBe(nonceIn(reportOnly));
  });

  it("an unknown mode gives the enforcing header, so a typo cannot weaken the policy", async () => {
    vi.stubEnv("WEB_CSP_MODE", "disabled");
    const response = await proxy(new NextRequest("http://localhost/"));
    expect(response.headers.get(CSP_REPORT_ONLY_HEADER)).toBeNull();
    expect(response.headers.get(CSP_HEADER)).toContain("script-src 'self'");
  });
});
