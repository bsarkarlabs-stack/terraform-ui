import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  flags: {} as Record<string, boolean>,
  run: { ok: false, kind: "not_found" } as Record<string, unknown>,
  role: "approver",
}));

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
  useRouter: () => ({ refresh: () => undefined }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/app/requests/[id]/runs/[runId]/actions", () => ({ retryRunAction: vi.fn() }));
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
vi.mock("@/lib/api/plan-review", () => ({ getRequestRun: async () => mocks.run }));
vi.mock("@/lib/features", () => ({
  featureEnabled: async (name: string) => mocks.flags[name] === true,
}));

import RequestRunPage from "./page";

const RUN = {
  id: "run-1",
  state: "partially_failed",
  plan_id: "plan-1",
  target_key: "dev-ap-south",
  attempt: 2,
  started_at: "2026-12-31T10:00:00Z",
  finished_at: "2026-12-31T10:01:00Z",
  summary: "Stopped after one of two operations",
  simulated: true,
};

async function render(): Promise<string> {
  const element = await RequestRunPage({
    params: Promise.resolve({ id: "REQ-1", runId: "run-1" }),
    searchParams: Promise.resolve({ project: "demo" }),
  });
  return renderToStaticMarkup(element);
}

beforeEach(() => {
  mocks.flags = { simulated_apply: true };
  mocks.run = { ok: true, data: RUN };
  mocks.role = "approver";
});

describe("run review page states (G04, T-G03)", () => {
  it("flag off: the route answers not found, as for an unknown route", async () => {
    mocks.flags = {};
    await expect(render()).rejects.toThrow("notFound");
  });

  it("empty: a run that is not recorded gets a fixed empty state", async () => {
    mocks.run = { ok: false, kind: "not_found" };
    const html = await render();
    expect(html).toContain("No run yet");
  });

  it("denied: a role that cannot see the run gets the role message", async () => {
    mocks.run = { ok: false, kind: "forbidden" };
    const html = await render();
    expect(html).toContain("Not allowed for your role");
  });

  it("unavailable: a fixed error, with no run data", async () => {
    mocks.run = { ok: false, kind: "unavailable" };
    const html = await render();
    expect(html).toContain("The run could not be loaded. Try again in a moment.");
    expect(html).not.toContain("Stopped after one of two operations");
  });

  it("ready: shows the sanitized summary, the simulated banner and the partial-failure note", async () => {
    const html = await render();
    expect(html).toContain("Stopped after one of two operations");
    expect(html).toContain("Partly failed");
    expect(html).toContain("no Terraform plan or apply ran");
    expect(html).toContain("The run stopped partway");
  });

  it("offers the retry to an approver for a partly failed run", async () => {
    const html = await render();
    expect(html).toContain("Retry this run");
    expect(html).toContain("A retry starts a new attempt");
  });

  it("does not offer a retry to a viewer or for a run that succeeded", async () => {
    mocks.role = "viewer";
    expect(await render()).not.toContain("Retry this run");
    mocks.role = "approver";
    mocks.run = { ok: true, data: { ...RUN, state: "succeeded" } };
    expect(await render()).not.toContain("Retry this run");
  });
});
