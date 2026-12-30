import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

// T-C03: direct URLs under each identity. Unknown, forbidden, empty and failed stay distinct states, and a caller
// who may not use a page gets none of its data. Reconnect is covered in lib/live-events.test.ts.

const api = vi.hoisted(() => ({
  resolveProject: vi.fn(),
  listAudit: vi.fn(),
  getProject: vi.fn(),
  listTargets: vi.fn(),
  fetchCatalog: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ui", async () => await import("../components/ui"));
vi.mock("@/components/ApiStates", () => ({
  ForbiddenState: ({ what }: { what: string }) => <p>FORBIDDEN {what}</p>,
  UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p>,
}));
vi.mock("@/components/NewChangeForm", () => ({ NewChangeForm: () => <form>NEW CHANGE FORM</form> }));
vi.mock("@/components/ProjectForms", () => ({ ProjectSettingsForm: () => <form>SETTINGS FORM</form> }));
vi.mock("@/lib/project-session", () => ({ resolveProject: api.resolveProject }));
vi.mock("@/lib/api/audit-and-connections", () => ({ listAudit: api.listAudit }));
vi.mock("@/lib/api/projects", () => ({ getProject: api.getProject, listTargets: api.listTargets }));
vi.mock("@/lib/api/inventory", () => ({ listInventory: vi.fn(), listSelector: vi.fn() }));
vi.mock("@/lib/catalog-api", () => ({ fetchCatalog: api.fetchCatalog, fetchResourceForm: vi.fn() }));
vi.mock("@/lib/audit-filters", async () => await import("../lib/audit-filters"));
vi.mock("@/lib/selector-fields", async () => await import("../lib/selector-fields"));
vi.mock("@/lib/roles", async () => await import("../lib/roles"));
vi.mock("@/lib/catalog-view", async () => await import("../lib/catalog-view"));
vi.mock("@/components/ChoiceGate", async () => await import("../components/ChoiceGate"));

import AuditPage from "./audit/page";
import SettingsPage from "./projects/[id]/settings/page";
import NewChangePage from "./requests/new/page";

type Page = (props: never) => ReactElement;

async function renderStreamed(page: Page): Promise<string> {
  const outer = page({ searchParams: Promise.resolve({ project: "alpha" }) } as never) as ReactElement<{
    children: ReactElement;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

async function renderSettings(): Promise<string> {
  return renderToStaticMarkup(await SettingsPage({ params: Promise.resolve({ id: "alpha" }) }));
}

const member = (role: string) => ({ kind: "ok", project: { slug: "alpha", name: "Alpha", role }, projects: [] });
const project = (role: string) => ({
  ok: true,
  data: { slug: "alpha", name: "Alpha secret name", role, description: "", policy_label: "" },
});
const auditRow = {
  created_at: "2026-12-29T10:00:00Z",
  actor_id: "someone",
  action: "access.denied",
  outcome: "denied",
  target_type: "project",
  target_id: "alpha",
};

beforeEach(() => {
  Object.values(api).forEach((mock) => mock.mockReset());
  api.resolveProject.mockResolvedValue(member("auditor"));
  api.listTargets.mockResolvedValue({ ok: true, data: [] });
  api.fetchCatalog.mockResolvedValue({ ok: true, data: { items: [] } });
});

describe("audit page by direct URL", () => {
  it("shows the rows to an auditor", async () => {
    api.listAudit.mockResolvedValue({ ok: true, data: [auditRow] });
    expect(await renderStreamed(AuditPage as Page)).toContain("access.denied");
  });

  it("shows the forbidden state, and no rows or filters, to a requester", async () => {
    api.resolveProject.mockResolvedValue(member("requester"));
    api.listAudit.mockResolvedValue({ ok: false, kind: "forbidden" });
    const html = await renderStreamed(AuditPage as Page);
    expect(html).toContain("FORBIDDEN read the audit log");
    expect(html).not.toContain("<form");
  });

  it("keeps empty, failed and unknown apart", async () => {
    api.listAudit.mockResolvedValue({ ok: true, data: [] });
    expect(await renderStreamed(AuditPage as Page)).toContain("No events");

    api.listAudit.mockResolvedValue({ ok: false, kind: "unavailable" });
    expect(await renderStreamed(AuditPage as Page)).toContain("could not be loaded");

    api.resolveProject.mockResolvedValue({ kind: "unknown", id: "nope", projects: [] });
    expect(await renderStreamed(AuditPage as Page)).toContain("UNKNOWN nope");
  });
});

describe("new change page by direct URL", () => {
  it.each(["viewer", "auditor"])("is forbidden to a %s and reads nothing for the form", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = await renderStreamed(NewChangePage as Page);
    expect(html).toContain("FORBIDDEN create a change request");
    expect(api.listTargets).not.toHaveBeenCalled();
    expect(api.fetchCatalog).not.toHaveBeenCalled();
  });

  it.each(["requester", "approver", "admin"])("is open to a %s", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    expect(await renderStreamed(NewChangePage as Page)).not.toContain("FORBIDDEN");
    expect(api.listTargets).toHaveBeenCalledWith("alpha");
  });
});

describe("project settings by direct URL", () => {
  it.each(["viewer", "requester", "approver", "auditor"])("is forbidden to a %s, with no settings shown", async (role) => {
    api.getProject.mockResolvedValue(project(role));
    const html = await renderSettings();
    expect(html).toContain("FORBIDDEN");
    expect(html).not.toContain("SETTINGS FORM");
    expect(html).not.toContain("Alpha secret name");
  });

  it("shows the form to an admin", async () => {
    api.getProject.mockResolvedValue(project("admin"));
    expect(await renderSettings()).toContain("SETTINGS FORM");
  });

  it("keeps unknown and failed apart", async () => {
    api.getProject.mockResolvedValue({ ok: false, kind: "not_found" });
    expect(await renderSettings()).toContain("Project not found");
    api.getProject.mockResolvedValue({ ok: false, kind: "unavailable" });
    expect(await renderSettings()).toContain("could not be loaded");
  });
});
