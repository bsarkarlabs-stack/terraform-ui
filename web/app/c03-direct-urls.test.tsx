import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement } from "react";

// T-C03 (direct URLs, host): request detail, diff, plan and inventory item pages, plus the error and not-found
// boundaries, under requester and auditor identities. A caller the API refuses gets the same UNKNOWN state as an
// unknown id and no request or item data. Failed reads stay distinct from not found (notFound() throws here).
// Covered elsewhere: audit, new change, settings, users, projects, project overview (protected-pages.test.tsx),
// proxy 404s (proxy.test.ts). This file does not touch Neha's or Isha's test files.

const api = vi.hoisted(() => ({
  resolveProject: vi.fn(),
  getRequest: vi.fn(),
  getRequestDiff: vi.fn(),
  getValidationReport: vi.fn(),
  listAgents: vi.fn(),
  getInventoryItem: vi.fn(),
  getItemImpact: vi.fn(),
  getImportEligibility: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactElement | string }) => <a href={href}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("@/components/ApiStates", () => ({
  ForbiddenState: ({ what }: { what: string }) => <p>FORBIDDEN {what}</p>,
  UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p>,
}));
vi.mock("@/components/ui", async () => await import("../components/ui"));
vi.mock("@/components/RequestSubnav", () => ({ RequestSubnav: () => <nav>SUBNAV</nav> }));
vi.mock("@/components/StateBadge", () => ({ StateBadge: ({ state }: { state: string }) => <span>{state}</span> }));
vi.mock("@/components/agent-lease-holder", () => ({ AgentLeaseHolder: () => <span>HOLDER</span> }));
vi.mock("@/components/ValidationProgress", () => ({ ValidationProgress: () => <p>VALIDATION</p> }));
vi.mock("@/components/DiffView", () => ({ DiffView: () => <pre>DIFF BODY</pre> }));
vi.mock("@/lib/request-view", async () => await import("../lib/request-view"));
vi.mock("@/lib/inventory-view", async () => await import("../lib/inventory-view"));
vi.mock("@/lib/validation-report", async () => await import("../lib/validation-report"));
vi.mock("@/lib/selector-fields", async () => await import("../lib/selector-fields"));
vi.mock("@/lib/project-session", () => ({ resolveProject: api.resolveProject }));
vi.mock("@/lib/api/requests", () => ({ getRequest: api.getRequest, getRequestDiff: api.getRequestDiff }));
vi.mock("@/lib/api/validation", () => ({ getValidationReport: api.getValidationReport }));
vi.mock("@/lib/api/audit-and-connections", () => ({ listAgents: api.listAgents }));
vi.mock("@/lib/api/inventory", () => ({
  getInventoryItem: api.getInventoryItem,
  getItemImpact: api.getItemImpact,
  getImportEligibility: api.getImportEligibility,
}));

import ErrorPage from "./error";
import NotFound from "./not-found";
import RequestDetailPage from "./requests/[id]/page";
import RequestDiffPage from "./requests/[id]/diff/page";
import RequestPlanPage from "./requests/[id]/plan/page";
import InventoryItemPage from "./inventory/[itemId]/page";

const CODE = "REQ-ALPHA-1";
const ITEM = "0b9f3c1e-7a2d-4c11-9e55-2f4a6b8d1c30";
const member = (role: string) => ({ kind: "ok", project: { slug: "alpha", name: "Alpha", role }, projects: [] });
const requestFixture = {
  code: CODE,
  summary: "Alpha subnet request",
  state: "queued",
  origin: "dashboard",
  target_key: "dev",
  operation: "create",
  resource_type: "aws_subnet",
  configuration: { cidr_block: "10.0.0.0/24" },
  lease_holder: null,
  created_at: "2026-12-29T10:00:00Z",
  history: [],
};
const params = (id: string) => Promise.resolve({ id });
const itemParams = (itemId: string) => Promise.resolve({ itemId });
const search = (project?: string) => Promise.resolve(project === undefined ? {} : { project });

beforeEach(() => {
  Object.values(api).forEach((mock) => mock.mockReset());
  api.resolveProject.mockResolvedValue(member("auditor"));
  api.getRequest.mockResolvedValue({ ok: true, data: requestFixture });
  api.getRequestDiff.mockResolvedValue({
    ok: true,
    data: { code: CODE, revision: 1, changed_files: ["main.tf"], diff: "+ cidr", truncated: false, redacted_lines: 0, made_by: "agent" },
  });
  api.getValidationReport.mockResolvedValue({ ok: false, kind: "unavailable" });
  api.listAgents.mockResolvedValue({ ok: false, kind: "unavailable" });
});

describe("request detail by direct URL", () => {
  it.each(["requester", "auditor"])("shows the request to a %s (read is allowed to both)", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = renderToStaticMarkup(
      await RequestDetailPage({ params: params(CODE), searchParams: search("alpha") }),
    );
    expect(html).toContain(CODE);
    expect(html).not.toContain("UNKNOWN");
    expect(api.getRequest).toHaveBeenCalledWith("alpha", CODE);
  });

  it("shows UNKNOWN, and no request data, when the API refuses the caller", async () => {
    api.resolveProject.mockResolvedValue(member("requester"));
    api.getRequest.mockResolvedValue({ ok: false, kind: "forbidden" });
    const html = renderToStaticMarkup(
      await RequestDetailPage({ params: params(CODE), searchParams: search("alpha") }),
    );
    expect(html).toContain("UNKNOWN alpha");
    expect(html).not.toContain(CODE);
    expect(html).not.toContain("10.0.0.0/24");
  });

  it("throws notFound for a request the API reports as not found", async () => {
    api.getRequest.mockResolvedValue({ ok: false, kind: "not_found" });
    await expect(RequestDetailPage({ params: params("REQ-NOPE-9"), searchParams: search("alpha") })).rejects.toThrow(
      "notFound",
    );
  });

  it("keeps a failed read apart from not found and from forbidden", async () => {
    api.getRequest.mockResolvedValue({ ok: false, kind: "unavailable" });
    const html = renderToStaticMarkup(
      await RequestDetailPage({ params: params(CODE), searchParams: search("alpha") }),
    );
    expect(html).toContain("could not be loaded");
    expect(html).not.toContain("UNKNOWN");
    expect(html).not.toContain(CODE);
  });

  it("shows UNKNOWN for an unknown project and reads no request", async () => {
    api.resolveProject.mockResolvedValue({ kind: "unknown", id: "nope", projects: [] });
    const html = renderToStaticMarkup(
      await RequestDetailPage({ params: params(CODE), searchParams: search("nope") }),
    );
    expect(html).toContain("UNKNOWN nope");
    expect(api.getRequest).not.toHaveBeenCalled();
  });

  it("reads no request when the caller is in no project", async () => {
    api.resolveProject.mockResolvedValue({ kind: "none", projects: [] });
    const html = renderToStaticMarkup(await RequestDetailPage({ params: params(CODE), searchParams: search() }));
    expect(html).toContain("not in any project yet");
    expect(api.getRequest).not.toHaveBeenCalled();
  });
});

describe("request diff by direct URL", () => {
  it.each(["requester", "auditor"])("shows the diff to a %s", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = renderToStaticMarkup(await RequestDiffPage({ params: params(CODE), searchParams: search("alpha") }));
    expect(html).toContain("DIFF BODY");
  });

  it("shows UNKNOWN, and no diff, when the API refuses the caller", async () => {
    api.resolveProject.mockResolvedValue(member("auditor"));
    api.getRequest.mockResolvedValue({ ok: false, kind: "forbidden" });
    const html = renderToStaticMarkup(await RequestDiffPage({ params: params(CODE), searchParams: search("alpha") }));
    expect(html).toContain("UNKNOWN alpha");
    expect(html).not.toContain("DIFF BODY");
  });

  it("throws notFound for a missing request", async () => {
    api.getRequest.mockResolvedValue({ ok: false, kind: "not_found" });
    await expect(RequestDiffPage({ params: params("REQ-NOPE-9"), searchParams: search("alpha") })).rejects.toThrow(
      "notFound",
    );
  });
});

describe("request plan by direct URL", () => {
  it.each(["requester", "auditor"])("shows the plan page to a %s", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = renderToStaticMarkup(await RequestPlanPage({ params: params(CODE), searchParams: search("alpha") }));
    expect(html).toContain("plan review");
    expect(html).not.toContain("UNKNOWN");
  });

  it("shows UNKNOWN, and no plan, when the API refuses the caller", async () => {
    api.resolveProject.mockResolvedValue(member("requester"));
    api.getRequest.mockResolvedValue({ ok: false, kind: "forbidden" });
    const html = renderToStaticMarkup(await RequestPlanPage({ params: params(CODE), searchParams: search("alpha") }));
    expect(html).toContain("UNKNOWN alpha");
    expect(html).not.toContain("plan review");
  });

  it("keeps a failed read apart from not found", async () => {
    api.getRequest.mockResolvedValue({ ok: false, kind: "unavailable" });
    const html = renderToStaticMarkup(await RequestPlanPage({ params: params(CODE), searchParams: search("alpha") }));
    expect(html).toContain("could not be loaded");
    expect(html).not.toContain("plan review");
  });

  it("throws notFound for a missing request", async () => {
    api.getRequest.mockResolvedValue({ ok: false, kind: "not_found" });
    await expect(RequestPlanPage({ params: params("REQ-NOPE-9"), searchParams: search("alpha") })).rejects.toThrow(
      "notFound",
    );
  });
});

describe("inventory item by direct URL", () => {
  beforeEach(() => {
    api.getInventoryItem.mockResolvedValue({ ok: false, kind: "not_found" });
    api.getItemImpact.mockResolvedValue({ ok: false, kind: "unavailable" });
    api.getImportEligibility.mockResolvedValue({ ok: false, kind: "unavailable" });
  });

  it("shows UNKNOWN, and no item data, when the API refuses a requester", async () => {
    api.resolveProject.mockResolvedValue(member("requester"));
    api.getInventoryItem.mockResolvedValue({ ok: false, kind: "forbidden" });
    const html = renderToStaticMarkup(await InventoryItemPage({ params: itemParams(ITEM), searchParams: search("alpha") }));
    expect(html).toContain("UNKNOWN alpha");
    expect(html).not.toContain(ITEM);
  });

  it("throws notFound for a malformed item id without calling the API", async () => {
    await expect(InventoryItemPage({ params: itemParams("not-a-uuid"), searchParams: search("alpha") })).rejects.toThrow(
      "notFound",
    );
    expect(api.getInventoryItem).not.toHaveBeenCalled();
  });

  it("throws notFound for an item the API reports as not found in this project", async () => {
    await expect(InventoryItemPage({ params: itemParams(ITEM), searchParams: search("alpha") })).rejects.toThrow("notFound");
  });

  it("keeps a failed item read apart from not found", async () => {
    api.getInventoryItem.mockResolvedValue({ ok: false, kind: "unavailable" });
    const html = renderToStaticMarkup(await InventoryItemPage({ params: itemParams(ITEM), searchParams: search("alpha") }));
    expect(html).toContain("could not be loaded");
  });
});

describe("route error and not-found boundaries", () => {
  it("shows the error page without the raw error text", () => {
    const html = renderToStaticMarkup(
      <ErrorPage error={new Error("SECRET internal stack at /srv/api")} reset={() => undefined} />,
    );
    expect(html).toContain("Something went wrong on this page");
    expect(html).not.toContain("SECRET internal");
    expect(html).not.toContain("/srv/api");
  });

  it("shows the not-found page with a link back to the dashboard and no project data", () => {
    const html = renderToStaticMarkup(<NotFound />);
    expect(html).toContain("Page not found");
    expect(html).toContain('href="/"');
    expect(html).not.toContain("alpha");
  });
});
