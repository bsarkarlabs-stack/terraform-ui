// T-D04, component part: what the inventory pages show after a refresh failed, for import-only rows, for a shared security
// group, and when the project changes. The API answers are faked at the HTTP layer (simulated), so the real client,
// project check, view rules and components are used.
import { afterEach, describe, expect, it, vi } from "vitest";
import { isValidElement, type ReactElement, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
  useRouter: () => ({ refresh: vi.fn() }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: { href: string; children: ReactNode }) => <a {...props}>{children}</a>,
}));
vi.mock("@/lib/actions/discovery", () => ({ startDiscoveryRunAction: vi.fn() }));
vi.mock("@/components/ApiStates", () => ({ UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p> }));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/DiscoveryRunButton", async () => await import("../../components/DiscoveryRunButton"));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/lib/api/inventory", async () => await import("../../lib/api/inventory"));
vi.mock("@/lib/api/projects", async () => await import("../../lib/api/projects"));
vi.mock("@/lib/inventory-view", async () => await import("../../lib/inventory-view"));
vi.mock("@/lib/project-session", async () => await import("../../lib/project-session"));
vi.mock("@/lib/request-view", async () => await import("../../lib/request-view"));
vi.mock("@/lib/selector-fields", async () => await import("../../lib/selector-fields"));

import InventoryItemPage from "./[itemId]/page";
import InventoryPage from "./page";

const ID = "11111111-1111-4111-8111-11111111111a";
const ACCOUNT_SHAPE = "9".repeat(12);
const target = { key: "uat", label: "UAT", environment: "uat", region_label: "eu", status: "active" };
const project = (slug: string) => ({ slug, name: slug, role: "requester", description: "", policy_label: "" });

const run = (status: string, finished: string | null, error_code: string | null = null) => ({
  id: `run-${finished}`,
  kind: "aws",
  target: "uat",
  status,
  error_code,
  item_count: 1,
  started_at: "2026-12-30T08:00:00Z",
  finished_at: finished,
});
const GOOD = run("succeeded", "2026-12-30T09:00:00Z");

const group = (overrides: Record<string, unknown> = {}) => ({
  id: ID,
  target: "uat",
  account_ref: "acct-uat",
  region: "us-east-1",
  stack: null,
  terraform_address: null,
  resource_type: "security_group",
  identifier: "sg-0123456789abcdef0",
  name: "web",
  source_status: "ok",
  deployment_status: "deployed",
  deployment_reason: null,
  ownership_status: "unmanaged",
  ownership_reason: null,
  attributes: {},
  observed_run_id: "22222222-2222-4222-8222-22222222222b",
  observed_at: "2026-12-30T09:00:00Z",
  source_revision: null,
  freshness: "current",
  freshness_reason: null,
  ...overrides,
});
const DECLARED = {
  stack: "network",
  terraform_address: "aws_security_group.web",
  ownership_status: "managed",
  source_revision: "0123456789abcdef0123456789abcdef01234567",
  attributes: { source_file: "network/main.tf", used_by: "aws_instance.a,aws_instance.b", used_by_count: "2" },
};
const NO_IMPACT = {
  item_id: ID,
  sharing: "unknown",
  attachments: "not_collected",
  declared_users: [],
  declared_users_read: false,
  declared_user_count: null,
  other_targets: [],
  open_requests: [],
  open_request_count: 0,
};
const ELIGIBLE = { item_id: ID, status: "eligible", reason: null, message: null };

// "alpha" and "beta" are the caller's projects. Each known path answers 200 (a number answers that status), others 404.
function fakeApi(answers: Record<string, unknown>): string[] {
  const known: Record<string, unknown> = {
    "": [project("alpha"), project("beta")],
    "/alpha/targets": [target],
    "/alpha/discovery/runs": { runs: [GOOD] },
    "/beta/targets": [],
    "/beta/discovery/runs": { runs: [] },
    "/beta/inventory": { items: [] },
    ...answers,
  };
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string) => {
      const path = new URL(input).pathname.replace("/api/v1/projects", "");
      calls.push(path);
      const answer = known[path];
      if (typeof answer === "number") return new Response(JSON.stringify({ detail: `arn:aws raw ${ACCOUNT_SHAPE}` }), { status: answer });
      return new Response(JSON.stringify(answer ?? { detail: "not found" }), { status: answer === undefined ? 404 : 200 });
    }),
  );
  return calls;
}

async function listTree(query: Record<string, string> = {}): Promise<ReactElement> {
  const outer = InventoryPage({ searchParams: Promise.resolve({ project: "alpha", ...query }) }) as ReactElement<{
    children: ReactElement;
  }>;
  const inner = outer.props.children;
  return (await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props)) as ReactElement;
}
const list = async (query: Record<string, string> = {}) => renderToStaticMarkup(await listTree(query));
const detail = async (slug = "alpha", itemId = ID) =>
  renderToStaticMarkup(
    await InventoryItemPage({ params: Promise.resolve({ itemId }), searchParams: Promise.resolve({ project: slug }) }),
  );
const rowsOf = (html: string) => html.slice(html.indexOf("<tbody>"), html.indexOf("</tbody>"));

function keysOf(node: ReactNode, found: string[] = []): string[] {
  if (Array.isArray(node)) node.forEach((child) => keysOf(child, found));
  else if (isValidElement<{ children?: ReactNode }>(node)) {
    if (node.key !== null) found.push(node.key);
    keysOf(node.props.children, found);
  }
  return found;
}

afterEach(() => vi.unstubAllGlobals());

describe("refresh of a target that already has data", () => {
  it("offers a refresh and says when the last good one was", async () => {
    fakeApi({ "/alpha/inventory": { items: [group()] } });
    const html = await list();
    expect(html).toContain("Refresh inventory for UAT (uat)");
    expect(html).toContain("last good refresh 2026-12-30 09:00");
    expect(rowsOf(html)).toContain('<span class="badge good">Current</span>');
  });

  it("keeps the rows after a provider failure, marks them stale and gives a plain reason", async () => {
    const failed = run("failed", "2026-12-30T10:00:00Z", "UnauthorizedOperation");
    fakeApi({
      "/alpha/discovery/runs": { runs: [failed, GOOD] },
      "/alpha/inventory": { items: [group({ freshness: "stale", freshness_reason: "refresh_failed" })] },
    });
    const html = await list();
    expect(html).toContain("failed: AWS refused read access. The last good refresh was 2026-12-30 09:00");
    expect(html).not.toContain("UnauthorizedOperation");
    expect(rowsOf(html)).toContain("sg-0123456789abcdef0");
    expect(rowsOf(html)).toContain('<span class="badge attention">Stale</span>');
    expect(rowsOf(html)).not.toContain("Current");
    const warn = html.match(/<div class="alert warn" role="status">[\s\S]*?<\/div>/);
    expect(warn?.[0]).toBeDefined();
    expect(warn?.[0]).not.toContain("<button");
    expect(html).toContain("Refresh inventory for UAT (uat)");
  });

  it("does not start a second refresh while one runs, and keeps the earlier failure visible", async () => {
    const failed = run("failed", "2026-12-30T10:00:00Z", "Timeout");
    fakeApi({
      "/alpha/discovery/runs": { runs: [run("running", null), failed, GOOD] },
      "/alpha/inventory": { items: [group()] },
    });
    const html = await list();
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Refresh inventory for UAT/);
    expect(html).toContain("AWS did not answer in time");
  });

  it("shows a fixed message and no API text when the inventory cannot be read", async () => {
    fakeApi({ "/alpha/inventory": 503 });
    const html = await list();
    expect(html).toContain("The inventory could not be loaded");
    expect(html).not.toMatch(/arn:|\d{12}/);
  });

  it("shows the rows and says the refresh state is unknown when the runs cannot be read", async () => {
    fakeApi({ "/alpha/discovery/runs": 503, "/alpha/inventory": { items: [group()] } });
    const html = await list();
    expect(html).toContain("Refresh status could not be loaded.");
    expect(rowsOf(html)).toContain("sg-0123456789abcdef0");
    expect(html).not.toContain("Refresh inventory for");
    expect(html).not.toContain("Run discovery for");
    expect(html).not.toContain("No discovery run has been started");
    expect(html).not.toMatch(/arn:|(?<!\d)\d{12}(?!\d)/);
  });

  it("shows the observed time in UTC with the zone named", async () => {
    fakeApi({ "/alpha/inventory": { items: [group({ observed_at: "2026-12-30T11:00:00+02:00" })] } });
    const html = await list();
    expect(rowsOf(html)).toContain("2026-12-30 09:00 UTC");
    expect(html).toContain("last good refresh 2026-12-30 09:00 UTC");
  });

  it("never calls a row current when the API does not say so", async () => {
    fakeApi({ "/alpha/inventory": { items: [group({ freshness: undefined })] } });
    expect(rowsOf(await list())).toContain("Freshness unknown");
  });
});

describe("import-only and shared rows", () => {
  it("marks an AWS-only row import-only with no change link, and a managed row the other way round", async () => {
    fakeApi({ "/alpha/inventory": { items: [group()] } });
    const awsOnly = rowsOf(await list());
    expect(awsOnly).toContain("Import only");
    expect(awsOnly).toContain("AWS scan");
    expect(awsOnly).not.toContain("Request a change");

    fakeApi({ "/alpha/inventory": { items: [group(DECLARED)] } });
    const managed = rowsOf(await list());
    expect(managed).toContain("Request a change");
    expect(managed).toContain("Terraform source");
    expect(managed).toContain('<span class="badge attention">Shared</span>');
    expect(managed).not.toContain("Import only");
  });

  it.each(["unknown", "not_verified"])("keeps %s ownership visible and import-only", async (ownership_status) => {
    fakeApi({ "/alpha/inventory": { items: [group({ ownership_status })] } });
    const html = rowsOf(await list());
    expect(html).toContain("Unverified");
    expect(html).toContain("Import only");
    expect(html).not.toContain("Request a change");
  });
});

describe("changing project", () => {
  it("gives a target filter from another project its own answer, with no rows", async () => {
    fakeApi({ "/beta/inventory": 404 });
    const html = await list({ project: "beta", target: "uat" });
    expect(html).toContain("This target is not in this project");
    expect(html).not.toContain("UNKNOWN");
    expect(html).not.toContain("<tbody>");
  });

  it("resets the refresh button and the filters, so no message or choice carries over", async () => {
    fakeApi({
      "/alpha/inventory": { items: [] },
      "/beta/targets": [target],
      "/beta/discovery/runs": { runs: [GOOD] },
    });
    const alpha = keysOf(await listTree());
    const beta = keysOf(await listTree({ project: "beta" }));
    expect(alpha).toContain("alpha:uat");
    expect(beta).toContain("beta:uat");
    const formKey = (keys: string[]) => keys.find((key) => key.startsWith("["));
    expect(formKey(alpha)).toBeDefined();
    expect(formKey(alpha)).not.toBe(formKey(beta));
  });
});

describe("inventory item page", () => {
  const paths = (item: unknown, impact: unknown = NO_IMPACT, eligibility: unknown = ELIGIBLE) => ({
    [`/alpha/inventory/${ID}`]: item,
    [`/alpha/inventory/${ID}/impact`]: impact,
    [`/alpha/inventory/${ID}/import-eligibility`]: eligibility,
  });

  it("shows where the data comes from and hides account-shaped values", async () => {
    fakeApi(paths(group({ ...DECLARED, account_ref: ACCOUNT_SHAPE, name: `arn:aws:x:${ACCOUNT_SHAPE}` })));
    const html = await detail();
    for (const text of ["Terraform source", "network/main.tf", DECLARED.source_revision, "2026-12-30 09:00"]) {
      expect(html).toContain(text);
    }
    expect(html).not.toMatch(/arn:|(?<!\d)\d{12}(?!\d)/);
  });

  it("previews a shared security group with its users, targets and open requests", async () => {
    const impact = {
      ...NO_IMPACT,
      sharing: "shared",
      declared_users: ["aws_instance.a", "aws_instance.b"],
      declared_users_read: true,
      declared_user_count: 5,
      other_targets: ["prod"],
      open_requests: [{ code: "req-1", operation: "modify", resource_type: "aws_instance", state: "CodeReady", target: "uat" }],
      open_request_count: 1,
    };
    fakeApi(paths(group(DECLARED), impact));
    const html = await detail();
    for (const text of ["Shared:", "aws_instance.a", "and 3 more", "<li>prod</li>", "Code ready"]) expect(html).toContain(text);
    expect(html).toContain('href="/requests/req-1?project=alpha"');
    expect(html).toContain("Request a change");
  });

  it("says unknown, never unused, when nothing is known or the impact cannot be read", async () => {
    fakeApi(paths(group()));
    const html = await detail();
    expect(html).toContain("Sharing unknown:");
    expect(html).toContain("Not known. The Terraform source does not list users for this item.");
    fakeApi(paths(group(), 503));
    expect(await detail()).toContain("Treat it as unknown");
  });

  it("holds a stale AWS-only item from import and offers no change", async () => {
    const held = { item_id: ID, status: "unknown", reason: "stale_evidence", message: "held until a refresh" };
    fakeApi(paths(group({ freshness: "stale", freshness_reason: "not_seen" }), NO_IMPACT, held));
    const html = await detail();
    expect(html).toContain("The latest refresh did not see this item.");
    expect(html).toContain("It cannot be imported now: held until a refresh.");
    expect(html).not.toContain("Request a change");
  });

  it("links a stale item to the inventory page of its own target, to refresh it", async () => {
    fakeApi(paths(group({ freshness: "stale", freshness_reason: "refresh_failed", target: "uat" })));
    const html = await detail();
    expect(html).toContain("Stale:");
    expect(html).toMatch(/<a href="\/inventory\?project=alpha&amp;target=uat"[^>]*>Refresh the inventory<\/a>/);
  });

  it("is not found through another project, and a malformed id never reaches the API", async () => {
    fakeApi(paths(group()));
    await expect(detail("beta")).rejects.toThrow("notFound");
    const calls = fakeApi({});
    await expect(detail("alpha", "..%2Fruns")).rejects.toThrow("notFound");
    expect(calls).toEqual([""]);
  });
});
