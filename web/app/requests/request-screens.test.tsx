// T-C02, component part: what the dashboard, the list, the detail and the diff page show for requests of both origins.
// The API answers are faked at the HTTP layer, so the real client, project check and components are used.
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/ApiStates", () => ({ UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p> }));
vi.mock("@/components/ValidationProgress", () => ({ ValidationProgress: () => null }));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/agent-lease-holder", async () => await import("../../components/agent-lease-holder"));
vi.mock("@/components/DiffView", async () => await import("../../components/DiffView"));
vi.mock("@/components/RequestSubnav", async () => await import("../../components/RequestSubnav"));
vi.mock("@/components/StateBadge", async () => await import("../../components/StateBadge"));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/lib/api/audit-and-connections", async () => await import("../../lib/api/audit-and-connections"));
vi.mock("@/lib/api/projects", async () => await import("../../lib/api/projects"));
vi.mock("@/lib/api/requests", async () => await import("../../lib/api/requests"));
vi.mock("@/lib/api/validation", async () => await import("../../lib/api/validation"));
vi.mock("@/lib/api/inventory", async () => await import("../../lib/api/inventory"));
vi.mock("@/lib/audit-filters", async () => await import("../../lib/audit-filters"));
vi.mock("@/lib/catalog-api", async () => await import("../../lib/catalog-api"));
vi.mock("@/lib/catalog-view", async () => await import("../../lib/catalog-view"));
vi.mock("@/lib/roles", async () => await import("../../lib/roles"));
vi.mock("@/lib/selector-fields", async () => await import("../../lib/selector-fields"));
vi.mock("@/components/ChoiceGate", async () => await import("../../components/ChoiceGate"));
vi.mock("@/components/NewChangeForm", () => ({
  NewChangeForm: ({ selectors }: { selectors: { vpc?: { value: string }[] | null } }) => (
    <p>VPCS {selectors.vpc?.map((option) => option.value).join()}</p>
  ),
}));
vi.mock("@/lib/diff", async () => await import("../../lib/diff"));
vi.mock("@/lib/page-helpers", async () => await import("../../lib/page-helpers"));
vi.mock("@/lib/project-session", async () => await import("../../lib/project-session"));
vi.mock("@/lib/request-view", async () => await import("../../lib/request-view"));
vi.mock("@/lib/inventory-view", async () => await import("../../lib/inventory-view"));
vi.mock("@/lib/validation-report", async () => await import("../../lib/validation-report"));

import DashboardPage from "../page";
import RequestDiffPage from "./[id]/diff/page";
import RequestDetailPage from "./[id]/page";
import NewChangePage from "./new/page";
import RequestsPage from "./page";

const row = (code: string, origin: string, state: string) => ({
  code,
  state,
  origin,
  operation: "create",
  resource_type: "aws_subnet",
  summary: `summary of ${code}`,
  target_key: "uat",
  created_at: "2026-12-30T10:00:00Z",
});
const ROWS = [row("req-cur", "cursor", "Pending"), row("req-dash", "dashboard", "CodeReady")];
const moved = (from_state: string | null, to_state: string, actor_type: string, actor_id: string, at: string) => ({
  from_state,
  to_state,
  actor_type,
  actor_id,
  reason: null,
  at,
});
const HISTORY = [
  moved(null, "Pending", "user", "asha", "T1"),
  moved("Pending", "Claimed", "agent", "sim-agent", "T2"),
  moved("Claimed", "CodeReady", "agent", "sim-agent", "T3"),
];
const NO_DIFF = { code: "req-dash", revision: null, changed_files: [], diff: "", truncated: false, redacted_lines: 0, made_by: "Cursor Agent" };

// "alpha" is the caller's only project. Every other path answers 404, as the API does.
function fakeApi(answers: Record<string, unknown> = {}): string[] {
  const known: Record<string, unknown> = {
    "": [{ slug: "alpha", name: "Alpha", role: "requester", description: "", policy_label: "" }],
    "/alpha/requests": ROWS,
    "/alpha/requests/req-dash": { ...ROWS[1], configuration: {}, lease_holder: null, history: HISTORY },
    "/alpha/requests/req-dash/diff": NO_DIFF,
    "/alpha/targets": [],
    ...answers,
  };
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string) => {
      const path = new URL(input).pathname.replace("/api/v1/projects", "");
      calls.push(path);
      const body = known[path];
      return new Response(JSON.stringify(body ?? { detail: "not found" }), { status: body === undefined ? 404 : 200 });
    }),
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

// The page wraps one async component in a boundary. Static rendering cannot wait for it, so it is awaited here.
async function content(page: ReactElement): Promise<string> {
  const inner = (page.props as { children: ReactElement }).children;
  const rendered = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(rendered as ReactElement);
}
const search = (project: string) => Promise.resolve({ project });
const params = Promise.resolve({ id: "req-dash" });
const rowOf = (html: string, code: string) =>
  html.split("<tr>").filter((part) => part.includes(`/requests/${code}?`));

describe("both origins on the live lists", () => {
  it.each([
    ["dashboard", () => content(DashboardPage({ searchParams: search("alpha") }))],
    ["list", () => content(RequestsPage({ searchParams: search("alpha") }))],
  ])("%s shows each request once, with its origin and state", async (_name, render) => {
    fakeApi();
    const html = await render();
    expect(rowOf(html, "req-cur")).toHaveLength(1);
    expect(rowOf(html, "req-cur")[0]).toContain("<td>Cursor</td>");
    expect(rowOf(html, "req-cur")[0]).toContain("Pending");
    expect(rowOf(html, "req-dash")).toHaveLength(1);
    expect(rowOf(html, "req-dash")[0]).toContain("<td>Dashboard</td>");
    expect(rowOf(html, "req-dash")[0]).toContain("Code ready");
    // A01: dates are shown as "YYYY-MM-DD HH:MM", not as the raw ISO string.
    expect(rowOf(html, "req-dash")[0]).toContain("<td>2026-12-30 10:00</td>");
    expect(rowOf(html, "req-dash")[0]).not.toContain("2026-12-30T10:00:00Z");
  });

  it("list shows the operation in the portal words", async () => {
    fakeApi();
    const html = await content(RequestsPage({ searchParams: search("alpha") }));
    expect(rowOf(html, "req-dash")[0]).toContain("<td>Create</td>");
  });

  it.each([
    ["dashboard", () => content(DashboardPage({ searchParams: search("private") }))],
    ["list", () => content(RequestsPage({ searchParams: search("private") }))],
  ])("%s reads nothing of a project the caller is not in", async (_name, render) => {
    const calls = fakeApi();
    expect(await render()).toBe("<p>UNKNOWN private</p>");
    expect(calls).toEqual([""]);
  });
});

describe("request detail history", () => {
  it("shows every state change once, in the API's order", async () => {
    fakeApi();
    const html = renderToStaticMarkup(await RequestDetailPage({ params, searchParams: search("alpha") }));
    const table = html.slice(html.indexOf("Request history"));
    const rows = [...table.matchAll(/<tr>(<td>.*?)<\/tr>/g)].map((m) =>
      [...m[1].matchAll(/<td>(.*?)<\/td>/g)].map((cell) => cell[1]),
    );
    expect(rows).toEqual([
      ["T1", "asha", "-", "Pending", "-"],
      ["T2", "sim-agent", "Pending", "Claimed", "-"],
      ["T3", "sim-agent", "Claimed", "Code ready", "-"],
    ]);
  });
});

describe("new change page", () => {
  // The API checks a subnet or group against the target's VPC list, not the inventory selector, which can be empty.
  it.each([
    ["aws_security_group", ["/alpha/targets/uat/selectors/security_group", "/alpha/targets/uat/vpcs"]],
    ["aws_subnet", ["/alpha/targets/uat/vpcs"]],
  ])("offers a modify of %s the VPCs the API checks it against, of this target only", async (type, expected) => {
    const fields = [{ name: "vpc_id", kind: "text", required: false, description: "" }];
    const calls = fakeApi({
      "/alpha/targets": [{ key: "uat", label: "UAT", environment: "uat", region_label: "mock", status: "active" }],
      "/alpha/targets/uat/vpcs": [{ id: "vpc-mock-01", name: "main", cidr: "10.10.0.0/16", azs: [], route_tables: [], subnets: [] }],
      "/alpha/targets/uat/selectors/vpc": { kind: "vpc", target: "uat", options: [] },
      "/api/v1/catalog/resources": { provider_version: "5", items: [{ resource_type: type, state: "enabled" }] },
      [`/api/v1/catalog/resources/${type}/form`]: { resource_type: type, provider_version: "5", fields },
    });
    const html = await content(NewChangePage({ searchParams: Promise.resolve({ project: "alpha", target: "uat", type, operation: "modify" }) }));
    expect(html).toContain("VPCS vpc-mock-01");
    expect(calls.filter((path) => path.includes("/targets/")).sort()).toEqual(expected);
  });
});

describe("diff status", () => {
  const render = async () => renderToStaticMarkup(await RequestDiffPage({ params, searchParams: search("alpha") }));

  it("goes from no code, to claimed, to the submitted revision", async () => {
    fakeApi();
    expect(await render()).toContain("No code yet");

    fakeApi({
      "/alpha/requests/req-dash": { ...ROWS[1], state: "Claimed", configuration: {}, lease_holder: "sim-agent", history: [] },
    });
    expect(await render()).toContain("sim-agent has claimed this request");

    fakeApi({
      "/alpha/requests/req-dash/diff": { ...NO_DIFF, revision: 2, changed_files: ["main.tf"], diff: "+# marker" },
    });
    const html = await render();
    expect(html).toContain("attempt 2");
    expect(html).toContain("<code>main.tf</code>");
    expect(html).toContain("# marker");
  });
});
