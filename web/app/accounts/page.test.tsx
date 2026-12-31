import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

const api = vi.hoisted(() => ({
  resolveProject: vi.fn(),
  featureEnabled: vi.fn(),
  getConnections: vi.fn(),
  listConnections: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/components/ApiStates", () => ({
  UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p>,
}));
vi.mock("@/components/ManageForms", () => ({
  AwsAccountForm: () => <form>AWS ACCOUNT FORM</form>,
  RepositoryForm: () => <form>REPOSITORY FORM</form>,
}));
vi.mock("@/lib/project-session", () => ({ resolveProject: api.resolveProject }));
vi.mock("@/lib/features", () => ({ featureEnabled: api.featureEnabled }));
vi.mock("@/lib/api/audit-and-connections", () => ({ getConnections: api.getConnections }));
vi.mock("@/lib/api/connections", () => ({ listConnections: api.listConnections }));
vi.mock("./ConnectionTests", () => ({ ConnectionTests: () => <form>CONNECTION TESTS FORM</form> }));

import AccountsPage from "./page";

async function renderAccounts(): Promise<string> {
  const outer = AccountsPage({ searchParams: Promise.resolve({ project: "demo" }) }) as ReactElement<{
    children: ReactElement<{ searchParams: Promise<{ project?: string }> }>;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

describe("accounts page connection tests", () => {
  beforeEach(() => {
    api.resolveProject.mockResolvedValue({
      kind: "ok",
      project: { slug: "demo", name: "Demo", role: "admin" },
      projects: [{ slug: "demo", name: "Demo" }],
    });
    api.getConnections.mockResolvedValue({
      ok: true,
      data: { aws_accounts: [], repositories: [] },
    });
    api.listConnections.mockResolvedValue({ ok: true, data: [] });
  });

  it("shows no connection-test form when connection_tests is off", async () => {
    api.featureEnabled.mockResolvedValue(false);
    const html = await renderAccounts();
    expect(html).not.toContain("CONNECTION TESTS FORM");
    expect(api.listConnections).not.toHaveBeenCalled();
  });

  it("shows the simulated connection form for an admin when connection_tests is on", async () => {
    api.featureEnabled.mockResolvedValue(true);
    const html = await renderAccounts();
    expect(html).toContain("CONNECTION TESTS FORM");
    expect(api.listConnections).toHaveBeenCalledWith("demo");
  });
});

describe("accounts page empty states by role", () => {
  beforeEach(() => {
    api.featureEnabled.mockResolvedValue(false);
    api.getConnections.mockResolvedValue({
      ok: true,
      data: { aws_accounts: [], repositories: [] },
    });
  });

  it("does not tell a viewer to add a reference below", async () => {
    api.resolveProject.mockResolvedValue({
      kind: "ok",
      project: { slug: "demo", name: "Demo", role: "viewer" },
      projects: [{ slug: "demo", name: "Demo" }],
    });
    const html = await renderAccounts();
    expect(html).not.toContain("Add one below");
    expect(html).toContain("A project admin adds account references.");
    expect(html).toContain("A project admin adds repository references.");
    expect(html).not.toContain("AWS ACCOUNT FORM");
  });

  it("still points an admin to the form below", async () => {
    api.resolveProject.mockResolvedValue({
      kind: "ok",
      project: { slug: "demo", name: "Demo", role: "admin" },
      projects: [{ slug: "demo", name: "Demo" }],
    });
    const html = await renderAccounts();
    expect(html).toContain("Add one below.");
    expect(html).toContain("AWS ACCOUNT FORM");
  });
});
