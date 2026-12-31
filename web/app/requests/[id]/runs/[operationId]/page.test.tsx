import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  flags: {} as Record<string, boolean>,
  timeline: { ok: false, kind: "not_found" } as Record<string, unknown>,
  role: "approver",
}));

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/lib/project-session", () => ({
  resolveProject: async () => ({
    kind: "ok",
    project: { slug: "demo", name: "Demo", role: mocks.role, description: "", policy_label: "" },
    projects: [],
  }),
}));
vi.mock("@/lib/api/requests", () => ({
  getRequest: async () => ({
    ok: true,
    data: {
      code: "REQ-1",
      summary: "Add a subnet",
      target_key: "dev-ap-south",
      state: "failed",
      configuration: {},
      lease_holder: null,
      history: [],
    },
  }),
}));
vi.mock("@/lib/api/plan-review", () => ({ getRunTimeline: async () => mocks.timeline }));
vi.mock("@/lib/features", () => ({
  featureEnabled: async (name: string) => mocks.flags[name] === true,
}));

import RequestRunPage from "./page";

const OPERATION = "0123456789abcdef0123456789abcdef";

const TIMELINE = {
  operation_id: OPERATION,
  status: "failed_partial",
  simulated: true,
  events: [
    { seq: 1, event: "queued", status: "queued", reason: null, run_id: null, summary: null },
    { seq: 2, event: "partial_failure", status: "failed_partial", reason: null, run_id: 7, summary: { changed: 1, failed: 1 } },
    { seq: 3, event: "held", status: "held", reason: "state held after partial failure", run_id: null, summary: null },
  ],
};

async function render(): Promise<string> {
  const element = await RequestRunPage({
    params: Promise.resolve({ id: "REQ-1", operationId: OPERATION }),
    searchParams: Promise.resolve({ project: "demo" }),
  });
  return renderToStaticMarkup(element);
}

beforeEach(() => {
  mocks.flags = { simulated_apply: true };
  mocks.timeline = { ok: true, data: TIMELINE };
  mocks.role = "approver";
});

describe("run review page states (G03 timeline, G04)", () => {
  it("flag off: the route answers not found, as for an unknown route", async () => {
    mocks.flags = {};
    await expect(render()).rejects.toThrow("notFound");
  });

  it("empty: an operation that is not recorded gets a fixed empty state", async () => {
    mocks.timeline = { ok: false, kind: "not_found" };
    const html = await render();
    expect(html).toContain("No run yet");
    expect(html).toContain("This run is not recorded for this request");
  });

  it("denied: a role that cannot see the run gets the role message", async () => {
    mocks.timeline = { ok: false, kind: "forbidden" };
    const html = await render();
    expect(html).toContain("Not allowed for your role");
  });

  it("unavailable: a fixed error, with no timeline data", async () => {
    mocks.timeline = { ok: false, kind: "unavailable" };
    const html = await render();
    expect(html).toContain("The run could not be loaded. Try again in a moment.");
    expect(html).not.toContain("state held after partial failure");
  });

  it("ready: shows the simulated banner, the timeline in words and the hold note", async () => {
    const html = await render();
    expect(html).toContain("no Terraform plan or apply ran");
    expect(html).toContain("Partial failure, state held");
    expect(html).toContain("Partial failure");
    expect(html).toContain("changed 1, failed 1");
    expect(html).toContain("state held after partial failure");
    expect(html).toContain("Releasing it needs a new corrective plan and a new approval.");
  });

  it("offers no retry, dispatch or release control on the run page", async () => {
    const html = await render();
    expect(html).not.toMatch(/Retry/i);
    expect(html).not.toMatch(/<button/);
  });

  it("a succeeded operation shows no hold note", async () => {
    mocks.timeline = {
      ok: true,
      data: { ...TIMELINE, status: "succeeded", events: [{ seq: 1, event: "completed", status: "succeeded", reason: null, run_id: 7, summary: { changed: 2 } }] },
    };
    const html = await render();
    expect(html).toContain("Succeeded");
    expect(html).not.toContain("state held after partial failure");
  });
});
