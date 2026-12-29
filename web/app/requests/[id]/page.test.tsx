import { describe, expect, it, vi, beforeEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

const state: { leaseHolder: string | null } = { leaseHolder: null };

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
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

vi.mock("@/lib/project-session", () => ({
  resolveProject: async () => ({ kind: "ok", project: { slug: "alpha" } }),
}));

vi.mock("@/lib/api/requests", () => ({
  getRequest: async () => ({
    ok: true,
    data: {
      code: "req-0303",
      state: "Claimed",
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

describe("request detail lease holder (E.2, E.3)", () => {
  beforeEach(() => {
    state.leaseHolder = null;
  });

  it("shows the lease holder with a Busy badge when an agent holds the lease", async () => {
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
