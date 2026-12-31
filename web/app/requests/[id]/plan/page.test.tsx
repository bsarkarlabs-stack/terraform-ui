import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  flags: {} as Record<string, boolean>,
  plan: { ok: false, kind: "not_found" } as Record<string, unknown>,
  me: { ok: true, data: { login: "approver.one", platform_admin: false } } as Record<string, unknown>,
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
vi.mock("@/app/requests/[id]/plan/actions", () => ({ approvePlanAction: vi.fn(), rejectPlanAction: vi.fn() }));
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
      state: "planned",
      configuration: {},
      lease_holder: null,
      history: [],
    },
  }),
}));
vi.mock("@/lib/api/plan-review", () => ({
  getRequestPlan: async () => mocks.plan,
}));
vi.mock("@/lib/api/projects", () => ({ getMe: async () => mocks.me }));
vi.mock("@/lib/features", () => ({
  featureEnabled: async (name: string) => mocks.flags[name] === true,
}));

import RequestPlanPage from "./page";

const OPERATION = "0123456789abcdef0123456789abcdef";

const READY_PLAN = {
  ok: true,
  data: {
    id: "plan-1",
    state: "awaiting_approval",
    target_key: "dev-ap-south",
    source_commit: "0123456789abcdef0123456789abcdef01234567",
    workflow_ref: "refs/heads/main",
    counts: { create: 1, update: 2, replace: 0, destroy: 0 },
    requested_by: "requester.one",
    approved_by: null,
    rejected_by: null,
    rejection_reason: null,
    stale_reason: null,
    expires_at: "2027-01-01T00:00:00Z",
    simulated: true,
    operation_id: null,
  },
};

async function render(): Promise<string> {
  const element = await RequestPlanPage({
    params: Promise.resolve({ id: "REQ-1" }),
    searchParams: Promise.resolve({ project: "demo" }),
  });
  return renderToStaticMarkup(element);
}

beforeEach(() => {
  mocks.flags = { plan_and_approval: true, simulated_apply: true };
  mocks.plan = { ok: false, kind: "not_found" };
  mocks.me = { ok: true, data: { login: "approver.one", platform_admin: false } };
  mocks.role = "approver";
});

describe("plan review page states (G04)", () => {
  it("flag off: keeps the pending state and offers no decision", async () => {
    mocks.flags = {};
    const html = await render();
    expect(html).toContain("Plan review is not connected yet");
    expect(html).not.toContain("Approve plan");
    expect(html).not.toContain("Reject plan");
  });

  it("empty: no plan yet, with a fixed message and no decision", async () => {
    const html = await render();
    expect(html).toContain("No plan yet");
    expect(html).toContain("No plan has been made for this request yet.");
    expect(html).not.toContain("Approve plan");
  });

  it("denied: a role that cannot see the plan gets the role message, not the plan", async () => {
    mocks.plan = { ok: false, kind: "forbidden" };
    const html = await render();
    expect(html).toContain("Not allowed for your role");
    expect(html).not.toContain("Approval expires");
  });

  it("unavailable: a fixed error with no plan data", async () => {
    mocks.plan = { ok: false, kind: "unavailable" };
    const html = await render();
    expect(html).toContain("The plan could not be loaded. Try again in a moment.");
    expect(html).not.toContain("Source commit");
  });

  it("ready: shows counts, approval identity, the simulated banner and the decision for an approver", async () => {
    mocks.plan = READY_PLAN;
    const html = await render();
    expect(html).toContain("1 to create, 2 to change, 0 to replace, 0 to destroy");
    expect(html).toContain("requester.one");
    expect(html).toContain("0123456789abcdef0123456789abcdef01234567");
    expect(html).toContain("no Terraform plan or apply ran");
    expect(html).toContain("Approve plan");
    expect(html).toContain("Reject plan");
  });

  it("ready for the requester: the plan is shown, with no decision and an explanation", async () => {
    mocks.plan = READY_PLAN;
    mocks.me = { ok: true, data: { login: "requester.one", platform_admin: false } };
    const html = await render();
    expect(html).toContain("1 to create");
    expect(html).not.toContain("Approve plan");
    expect(html).toContain("Only a project approver can approve or reject this plan.");
  });

  it("no decision when the identity cannot be loaded, so self-approval cannot be checked", async () => {
    mocks.plan = READY_PLAN;
    mocks.me = { ok: false, kind: "unavailable" };
    const html = await render();
    expect(html).not.toContain("Approve plan");
  });

  it("rejected: shows the rejection reason and no decision", async () => {
    mocks.plan = { ok: true, data: { ...READY_PLAN.data, state: "rejected", rejection_reason: "wrong account", rejected_by: "approver.one" } };
    const html = await render();
    expect(html).toContain("Rejected: wrong account");
    expect(html).not.toContain("Approve plan");
  });

  it("stale: names the stale reason and asks for a new plan", async () => {
    mocks.plan = { ok: true, data: { ...READY_PLAN.data, state: "stale", stale_reason: "the source commit changed" } };
    const html = await render();
    expect(html).toContain("stale: the source commit changed");
    expect(html).not.toContain("Approve plan");
  });

  it("does not link to the run review when the run flag is off", async () => {
    mocks.plan = { ok: true, data: { ...READY_PLAN.data, operation_id: OPERATION } };
    mocks.flags = { plan_and_approval: true, simulated_apply: false };
    const html = await render();
    expect(html).not.toContain("Open the run review");
  });

  it("links to the run review when the run flag is on", async () => {
    mocks.plan = { ok: true, data: { ...READY_PLAN.data, operation_id: OPERATION } };
    const html = await render();
    expect(html).toContain(`/requests/REQ-1/runs/${OPERATION}?project=demo`);
  });
});
