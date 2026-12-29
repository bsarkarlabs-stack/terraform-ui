import { describe, expect, it, vi, beforeEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

// The inventory page shows the status the API sends for each row (DEF-10 gate runs in the API). These tests check
// that "Deployed" appears only when the API says deployed, and that a not-verified row is never shown as Deployed.

const api = vi.hoisted(() => ({
  listDiscoveryRuns: vi.fn(),
  listInventory: vi.fn(),
  listTargets: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ApiStates", () => ({ UnknownOrForbidden: () => null }));
vi.mock("@/components/DiscoveryRunButton", () => ({ DiscoveryRunButton: () => null }));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/lib/project-session", () => ({
  resolveProject: async () => ({ kind: "ok", project: { slug: "alpha", name: "Alpha" } }),
}));
vi.mock("@/lib/api/inventory", () => ({
  listDiscoveryRuns: api.listDiscoveryRuns,
  listInventory: api.listInventory,
}));
vi.mock("@/lib/api/projects", () => ({ listTargets: api.listTargets }));
// The page's own pure helpers are the real modules. Vitest does not resolve the @/ alias for them, so they are named
// here by their relative path.
vi.mock("@/lib/inventory-view", async () => await import("../../lib/inventory-view"));
vi.mock("@/lib/selector-fields", async () => await import("../../lib/selector-fields"));

import InventoryPage from "./page";

const target = { key: "uat-main", label: "UAT", environment: "uat", region_label: "eu", status: "ready" };

function item(overrides: Record<string, unknown>) {
  return {
    id: "11111111-1111-4111-8111-111111111111",
    target: "uat-main",
    account_ref: "uat",
    region: "eu-west-1",
    stack: "network",
    terraform_address: "aws_subnet.private_a",
    resource_type: "aws_subnet",
    identifier: "subnet-0abc",
    name: "private-a",
    source_status: "ok",
    deployment_status: "deployed",
    deployment_reason: null,
    ownership_status: "managed",
    ownership_reason: null,
    attributes: {},
    observed_run_id: "22222222-2222-4222-8222-222222222222",
    observed_at: "2026-12-29T10:00:00Z",
    ...overrides,
  };
}

// The page wraps its async content in Streamed. The test renders that content directly, so no Suspense is needed.
async function renderInventory(): Promise<string> {
  const outer = InventoryPage({ searchParams: Promise.resolve({ project: "alpha" }) }) as ReactElement<{
    children: ReactElement<{ searchParams: Promise<{ project: string }> }>;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

describe("Inventory row status comes from the API (DEF-10)", () => {
  beforeEach(() => {
    api.listTargets.mockReset();
    api.listDiscoveryRuns.mockReset();
    api.listInventory.mockReset();
    api.listTargets.mockResolvedValue({ ok: true, data: [target] });
    api.listDiscoveryRuns.mockResolvedValue({ ok: true, data: { runs: [] } });
  });

  it("shows Deployed when the API reports the item as deployed and managed", async () => {
    api.listInventory.mockResolvedValue({ ok: true, data: { items: [item({})] } });
    const html = await renderInventory();
    expect(html).toContain('<span class="badge good">Deployed</span>');
    expect(html).toContain("<td>Deployed</td>");
    expect(html).not.toContain("<td>Deployment not verified</td>");
  });

  it("never shows Deployed for a row the API reports as not verified, and shows it as Unverified", async () => {
    api.listInventory.mockResolvedValue({
      ok: true,
      data: {
        items: [item({ deployment_status: "not_verified", deployment_reason: "run_not_succeeded" })],
      },
    });
    const html = await renderInventory();
    expect(html).not.toContain('<span class="badge good">Deployed</span>');
    expect(html).toContain('<span class="badge attention">Unverified</span>');
    expect(html).toContain("<td>Deployment not verified</td>");
  });

});
