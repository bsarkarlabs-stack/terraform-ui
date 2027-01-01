import { describe, expect, it, vi, beforeEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

const state: { leaseHolder: string | null } = { leaseHolder: null };
// The project's agents list (GET /agents), paged. A holder whose session is lost must not show Busy.
const agentsState: { items: Array<Record<string, unknown>>; requestState: string } = { items: [], requestState: "Claimed" };

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
  useRouter: () => ({ refresh: () => undefined }),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

// The page imports through the @/ alias, which vitest does not resolve. The real component is loaded by relative path.
vi.mock("@/components/agent-lease-holder", async () => await import("../../../components/agent-lease-holder"));
vi.mock("@/components/ApiStates", () => ({ UnknownOrForbidden: () => null }));
vi.mock("@/components/RequestSubnav", () => ({ RequestSubnav: () => null }));
vi.mock("@/components/StateBadge", () => ({ StateBadge: () => null }));
vi.mock("@/components/ui", () => ({
  DefinitionList: () => null,
  EmptyState: () => null,
  ErrorState: () => null,
  PageHeader: () => null,
  TableWrap: () => null,
}));

vi.mock("@/lib/request-view", async () => await import("../../../lib/request-view"));
vi.mock("@/lib/inventory-view", async () => await import("../../../lib/inventory-view"));
vi.mock("@/lib/validation-report", async () => await import("../../../lib/validation-report"));
// The real panel needs the real ui parts, which this file replaces; only the source it receives is checked here.
vi.mock("@/components/ValidationProgress", () => ({
  ValidationProgress: ({ source }: { source: { kind: string } }) => <p>validation:{source.kind}</p>,
}));
// The feedback panel is replaced here; its own rules are tested in components/validation-feedback.test.tsx.
vi.mock("@/components/validation-feedback", () => ({
  ValidationFeedback: ({ feedback }: { feedback: { status: string } | null }) => (
    <p>feedback:{feedback === null ? "none" : feedback.status}</p>
  ),
}));
// Flags (D-035): off unless a test turns them on.
const flags: { feedback: boolean; plan: boolean } = { feedback: false, plan: false };
vi.mock("@/lib/validation-feedback-flag", () => ({ validationFeedbackEnabled: async () => flags.feedback }));
// Only plan_and_approval follows the test flag. The Cursor context and recovery panels stay off here (their own tests cover them).
vi.mock("@/lib/features", () => ({ featureEnabled: async (name: string) => (name === "plan_and_approval" ? flags.plan : false) }));
vi.mock("@/lib/api/cursor-context", () => ({ getCursorContext: async () => ({ ok: false, kind: "unavailable" }) }));
vi.mock("@/components/cursor-context-panel", () => ({ CursorContextPanel: () => null }));
vi.mock("@/components/recovery-timeline-panel", () => ({ RecoveryTimelinePanel: () => null }));
const reportState: { result: Record<string, unknown> } = { result: { ok: false, kind: "unavailable" } };
vi.mock("@/lib/api/validation", () => ({ getValidationReport: async () => reportState.result }));

vi.mock("@/lib/project-session", () => ({
  resolveProject: async () => ({ kind: "ok", project: { slug: "alpha" } }),
}));

vi.mock("@/lib/api/audit-and-connections", () => ({
  listAgents: async () => ({ ok: true, data: { items: agentsState.items, total: agentsState.items.length } }),
}));

vi.mock("@/lib/api/requests", () => ({
  getRequest: async () => ({
    ok: true,
    data: {
      code: "req-0303",
      state: agentsState.requestState,
      origin: "cursor",
      operation: "create",
      resource_type: "subnet",
      summary: "test",
      target_key: "dev",
      created_at: "2026-12-29T10:00:00Z",
      configuration: {},
      lease_holder: state.leaseHolder,
      history: [],
    },
  }),
}));

import RequestDetailPage from "./page";

async function render(leaseHolder: string | null) {
  state.leaseHolder = leaseHolder;
  const element = await RequestDetailPage({
    params: Promise.resolve({ id: "req-0303" }),
    searchParams: Promise.resolve({ project: "alpha" }),
  });
  return renderToStaticMarkup(element);
}

function activeAgent(name: string): Record<string, unknown> {
  return {
    name,
    session_id: "s-1",
    execution_mode: "manual_ide",
    session_status: "active",
    status_label: "connected",
    source: "cursor_manual",
    last_heartbeat_at: "2026-12-29T10:00:00Z",
    heartbeat_fresh: true,
    busy: false,
    active_request_code: null,
    last_attempt_failed: false,
  };
}

describe("request detail lease holder (E.2, E.3)", () => {
  beforeEach(() => {
    state.leaseHolder = null;
    agentsState.items = [];
  });

  it("shows Disconnected, not Busy, when the holder's session is lost", async () => {
    agentsState.items = [
      { ...activeAgent("cursor-alpha"), session_status: "lost", status_label: "disconnected", heartbeat_fresh: false },
    ];
    const html = await render("cursor-alpha");
    expect(html).toContain("cursor-alpha");
    expect(html).toContain("Disconnected");
    expect(html).not.toContain("Busy");
  });

  it("shows the holder's name with no status badge when the holder is not on the agents page", async () => {
    agentsState.items = [];
    const html = await render("cursor-alpha");
    expect(html).toContain("Claimed by the agent");
    expect(html).toContain("<strong>cursor-alpha</strong>");
    expect(html).not.toContain("badge");
  });

  it("shows the lease holder with a Busy badge when an agent holds the lease", async () => {
    agentsState.items = [activeAgent("cursor-alpha")];
    const html = await render("cursor-alpha");
    expect(html).toContain("Claimed by the agent");
    expect(html).toContain("cursor-alpha");
    expect(html).toContain('<span class="badge working">Busy</span>');
  });

  it("says no agent holds the request when there is no lease", async () => {
    const html = await render(null);
    expect(html).toContain("No agent holds this request right now.");
    expect(html).not.toContain("Busy");
    expect(html).not.toContain("Claimed by the agent");
  });
});

describe("request detail lifecycle states (C01)", () => {
  async function render(requestState: string): Promise<string> {
    agentsState.requestState = requestState;
    const element = await RequestDetailPage({
      params: Promise.resolve({ id: "req-0303" }),
      searchParams: Promise.resolve({ project: "alpha" }),
    });
    agentsState.requestState = "Claimed";
    return renderToStaticMarkup(element);
  }

  it.each([
    ["CodeCommitted", "Code committed"],
    ["Planning", "Planning"],
    ["AwaitingApproval", "Awaiting approval"],
    ["Applying", "Applying"],
    ["Verifying", "Verifying"],
  ])("marks %s as the current step of the main path, once", async (requestState, label) => {
    const html = await render(requestState);
    expect(html).toContain(`<li class="current" aria-current="step">${label}</li>`);
    expect(html.match(/aria-current="step"/g)).toHaveLength(1);
    expect(html).toContain('role="status"');
  });

  it("shows NeedsCorrection off the main path with the next steps", async () => {
    const html = await render("NeedsCorrection");
    expect(html).toContain('<li class="current" aria-current="step">Needs correction</li>');
    expect(html).toContain("claim it again");
  });
});

describe("request detail validation panel (F06)", () => {
  it("shows the panel's error state when the report cannot be loaded, and keeps the page", async () => {
    const html = await render("cursor-alpha");
    expect(html).toContain("validation:error");
    expect(html).toContain("Claimed by the agent");
  });

  it("passes the loaded report to the panel", async () => {
    reportState.result = {
      ok: true,
      data: { code: "req-0303", latest_revision: null, max_attempts: 3, failed_attempts: 0, runs: [], commit: null },
    };
    const html = await render(null);
    reportState.result = { ok: false, kind: "unavailable" };
    expect(html).toContain("validation:empty");
  });

  it("hides the feedback panel and the plan link while their flags are off (default)", async () => {
    flags.feedback = false;
    flags.plan = false;
    reportState.result = { ok: true, data: { code: "req-0303", latest_revision: null, max_attempts: 3, failed_attempts: 0, runs: [], commit: null, feedback: { status: "failed" } } };
    const html = await render(null);
    reportState.result = { ok: false, kind: "unavailable" };
    expect(html).not.toContain("feedback:");
    expect(html).not.toContain("Open the plan review");
    expect(html).toContain("<h2>Plan</h2>");
  });

  it("shows the plan link when plan_and_approval is on, and the feedback panel when validation_feedback is on", async () => {
    flags.feedback = true;
    flags.plan = true;
    reportState.result = { ok: true, data: { code: "req-0303", latest_revision: 2, max_attempts: 3, failed_attempts: 1, runs: [], commit: null, feedback: { status: "failed" } } };
    const html = await render(null);
    reportState.result = { ok: false, kind: "unavailable" };
    flags.feedback = false;
    flags.plan = false;
    expect(html).toContain("feedback:failed");
    expect(html).toContain('href="/requests/req-0303/plan?project=alpha"');
    expect(html).not.toContain("No plan yet");
  });

  it("passes the correction feedback of the report to the feedback panel, and none when the report fails", async () => {
    flags.feedback = true;
    reportState.result = {
      ok: true,
      data: {
        code: "req-0303",
        latest_revision: 2,
        max_attempts: 3,
        failed_attempts: 1,
        runs: [],
        commit: null,
        feedback: { status: "failed" },
      },
    };
    const withFeedback = await render(null);
    reportState.result = { ok: false, kind: "unavailable" };
    const withoutReport = await render(null);
    flags.feedback = false;
    expect(withFeedback).toContain("feedback:failed");
    expect(withoutReport).toContain("feedback:none");
  });
});
