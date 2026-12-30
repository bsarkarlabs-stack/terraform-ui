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
  listProjects: vi.fn(),
  getMe: vi.fn(),
  listMembers: vi.fn(),
  listAgents: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ui", async () => await import("../components/ui"));
vi.mock("@/components/ApiStates", () => ({
  ForbiddenState: ({ what }: { what: string }) => <p>FORBIDDEN {what}</p>,
  UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p>,
}));
vi.mock("@/components/NewChangeForm", () => ({ NewChangeForm: () => <form>NEW CHANGE FORM</form> }));
vi.mock("@/components/ProjectForms", () => ({
  ProjectSettingsForm: () => <form>SETTINGS FORM</form>,
  ProjectCreateForm: () => <form>CREATE FORM</form>,
}));
vi.mock("@/components/ManageForms", () => ({
  MemberAddForm: () => <form>MEMBER ADD FORM</form>,
  MemberRowActions: () => <span>MEMBER ACTIONS</span>,
}));
vi.mock("@/components/agent-status-table", () => ({
  AgentStatusTable: () => <p>AGENT TABLE</p>,
}));
vi.mock("@/lib/project-session", () => ({ resolveProject: api.resolveProject }));
vi.mock("@/lib/api/audit-and-connections", () => ({ listAudit: api.listAudit, listAgents: api.listAgents }));
vi.mock("@/lib/api/projects", () => ({
  getProject: api.getProject,
  listTargets: api.listTargets,
  listProjects: api.listProjects,
  getMe: api.getMe,
}));
vi.mock("@/lib/api/references", () => ({ listMembers: api.listMembers }));
vi.mock("@/lib/api/inventory", () => ({ listInventory: vi.fn(), listSelector: vi.fn() }));
vi.mock("@/lib/catalog-api", () => ({ fetchCatalog: api.fetchCatalog, fetchResourceForm: vi.fn() }));
vi.mock("@/lib/audit-filters", async () => await import("../lib/audit-filters"));
vi.mock("@/lib/selector-fields", async () => await import("../lib/selector-fields"));
vi.mock("@/lib/roles", async () => await import("../lib/roles"));
vi.mock("@/lib/catalog-view", async () => await import("../lib/catalog-view"));
vi.mock("@/components/ChoiceGate", async () => await import("../components/ChoiceGate"));
vi.mock("@/lib/agent-execution-status", async () => await import("../lib/agent-execution-status"));

import AuditPage from "./audit/page";
import SettingsPage from "./projects/[id]/settings/page";
import NewChangePage from "./requests/new/page";
import UsersPage from "./users/page";
import ProjectsPage from "./projects/page";
import NewProjectPage from "./projects/new/page";
import ProjectOverviewPage from "./projects/[id]/page";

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

async function renderUsers(project = "alpha"): Promise<string> {
  const outer = UsersPage({ searchParams: Promise.resolve({ project }) }) as ReactElement<{
    children: ReactElement;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

async function renderProjects(): Promise<string> {
  const outer = ProjectsPage() as ReactElement<{ children: ReactElement }>;
  const inner = outer.props.children;
  const content = await (inner.type as () => Promise<ReactNode>)();
  return renderToStaticMarkup(content as ReactElement);
}

async function renderNewProject(): Promise<string> {
  const outer = NewProjectPage() as ReactElement<{ children: ReactElement }>;
  const inner = outer.props.children;
  const content = await (inner.type as () => Promise<ReactNode>)();
  return renderToStaticMarkup(content as ReactElement);
}

async function renderOverview(id = "alpha"): Promise<string> {
  return renderToStaticMarkup(await ProjectOverviewPage({ params: Promise.resolve({ id }) }));
}

const member = (role: string) => ({ kind: "ok", project: { slug: "alpha", name: "Alpha", role }, projects: [] });
const project = (role: string) => ({
  ok: true,
  data: { slug: "alpha", name: "Alpha secret name", role, description: "", policy_label: "" },
});
const listedProject = (role: string) => ({
  slug: "alpha",
  name: "Alpha secret name",
  role,
  description: "",
  policy_label: "",
});
const memberRow = { login: "e2e-admin", display_name: "Admin", role: "admin" };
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
  api.listProjects.mockResolvedValue({ ok: true, data: [listedProject("admin")] });
  api.getMe.mockResolvedValue({ ok: true, data: { login: "e2e-admin", platform_admin: true } });
  api.listMembers.mockResolvedValue({ ok: true, data: [memberRow] });
  api.listAgents.mockResolvedValue({ ok: true, data: { items: [], total: 0 } });
  api.getProject.mockResolvedValue(project("admin"));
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

describe("users page by direct URL", () => {
  it.each(["viewer", "requester", "approver", "auditor"])(
    "lets a %s read members, and shows no add or change form",
    async (role) => {
      api.resolveProject.mockResolvedValue(member(role));
      const html = await renderUsers();
      expect(html).toContain("e2e-admin");
      expect(html).not.toContain("MEMBER ADD FORM");
      expect(html).not.toContain("MEMBER ACTIONS");
      expect(html).toContain("Only project admins can add members or change roles.");
    },
  );

  it("shows the add and change forms to an admin", async () => {
    api.resolveProject.mockResolvedValue(member("admin"));
    const html = await renderUsers();
    expect(html).toContain("MEMBER ADD FORM");
    expect(html).toContain("MEMBER ACTIONS");
  });

  it("keeps unknown, empty, failed and forbidden apart", async () => {
    api.resolveProject.mockResolvedValue({ kind: "unknown", id: "nope", projects: [] });
    expect(await renderUsers("nope")).toContain("UNKNOWN nope");
    expect(api.listMembers).not.toHaveBeenCalled();

    api.resolveProject.mockResolvedValue({ kind: "none", projects: [] });
    expect(await renderUsers()).toContain("You are not in any project yet");

    api.resolveProject.mockResolvedValue(member("admin"));
    api.listMembers.mockResolvedValue({ ok: true, data: [] });
    expect(await renderUsers()).toContain("No members");

    api.listMembers.mockResolvedValue({ ok: false, kind: "unavailable" });
    expect(await renderUsers()).toContain("could not be loaded");

    api.listMembers.mockResolvedValue({ ok: false, kind: "forbidden" });
    expect(await renderUsers()).toContain("UNKNOWN alpha");
  });

  it("shows no members when the API refuses the caller as signed out", async () => {
    api.resolveProject.mockResolvedValue({ kind: "unavailable" });
    const html = await renderUsers();
    expect(html).toContain("not reachable");
    expect(html).not.toContain("e2e-admin");
    expect(api.listMembers).not.toHaveBeenCalled();
  });
});

describe("projects list by direct URL", () => {
  it("shows the empty state, and no create button, when the caller has no project", async () => {
    api.listProjects.mockResolvedValue({ ok: true, data: [] });
    api.getMe.mockResolvedValue({ ok: true, data: { login: "e2e-requester", platform_admin: false } });
    const html = await renderProjects();
    expect(html).toContain("You are not in any project yet");
    expect(html).not.toContain("Create project");
  });

  it("shows the error state, and no project names, when the list fails", async () => {
    api.listProjects.mockResolvedValue({ ok: false, kind: "unavailable" });
    const html = await renderProjects();
    expect(html).toContain("could not be loaded");
    expect(html).not.toContain("Alpha secret name");
  });

  it("hides Create project from a caller who is not a platform admin", async () => {
    api.getMe.mockResolvedValue({ ok: true, data: { login: "e2e-requester", platform_admin: false } });
    expect(await renderProjects()).not.toContain("Create project");
  });

  it("offers Create project to a platform admin", async () => {
    expect(await renderProjects()).toContain("Create project");
  });
});

describe("new project page by direct URL", () => {
  it("is forbidden to a caller who is not a platform admin, with no create form", async () => {
    api.getMe.mockResolvedValue({ ok: true, data: { login: "e2e-requester", platform_admin: false } });
    const html = await renderNewProject();
    expect(html).toContain("FORBIDDEN create a project");
    expect(html).not.toContain("CREATE FORM");
  });

  it("shows the create form to a platform admin", async () => {
    expect(await renderNewProject()).toContain("CREATE FORM");
  });

  it("shows the error state when identity cannot be read", async () => {
    api.getMe.mockResolvedValue({ ok: false, kind: "unauthorized" });
    const html = await renderNewProject();
    expect(html).toContain("not reachable");
    expect(html).not.toContain("CREATE FORM");
  });
});

describe("project overview by direct URL", () => {
  it("calls notFound for an unknown or unseen project, and shows no project name", async () => {
    api.getProject.mockResolvedValue({ ok: false, kind: "not_found" });
    await expect(renderOverview("nope")).rejects.toThrow("notFound");
    api.getProject.mockResolvedValue({ ok: false, kind: "forbidden" });
    await expect(renderOverview()).rejects.toThrow("notFound");
    expect(api.listTargets).not.toHaveBeenCalled();
  });

  it("keeps empty and failed apart, and does not leak the name on a signed-out read", async () => {
    api.getProject.mockResolvedValue(project("requester"));
    api.listTargets.mockResolvedValue({ ok: true, data: [] });
    const empty = await renderOverview();
    expect(empty).toContain("Alpha secret name");
    expect(empty).toContain("No targets yet");

    api.getProject.mockResolvedValue({ ok: false, kind: "unavailable" });
    const failed = await renderOverview();
    expect(failed).toContain("could not be loaded");
    expect(failed).not.toContain("Alpha secret name");

    api.getProject.mockResolvedValue({ ok: false, kind: "unauthorized" });
    const signedOut = await renderOverview();
    expect(signedOut).toContain("could not be loaded");
    expect(signedOut).not.toContain("Alpha secret name");
  });

  it("shows the project to a requester, an auditor and an admin", async () => {
    for (const role of ["requester", "auditor", "admin"]) {
      api.getProject.mockResolvedValue(project(role));
      const html = await renderOverview();
      expect(html).toContain("Alpha secret name");
      expect(html).toContain(role);
    }
  });
});
