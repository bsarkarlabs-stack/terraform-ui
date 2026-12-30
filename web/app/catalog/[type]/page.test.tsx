import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

// T-C03: /catalog/aws_* by direct URL. A viewer or auditor gets the forbidden state and no form.
// canCreateRequest is the real rule. The form, catalog read and API reads are faked.

const api = vi.hoisted(() => ({
  resolveProject: vi.fn(),
  listTargets: vi.fn(),
  listSelector: vi.fn(),
  fetchResourceForm: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("notFound");
  },
}));
vi.mock("@/components/ApiStates", () => ({
  ForbiddenState: ({ what }: { what: string }) => <p>FORBIDDEN {what}</p>,
  UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p>,
}));
vi.mock("@/components/ResourceRequestForm", () => ({
  ResourceRequestForm: () => <form>RESOURCE FORM</form>,
}));
vi.mock("@/components/ChoiceGate", () => ({
  ChoiceGate: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));
vi.mock("@/lib/project-session", () => ({ resolveProject: api.resolveProject }));
vi.mock("@/lib/api/projects", () => ({ listTargets: api.listTargets }));
vi.mock("@/lib/api/inventory", () => ({ listSelector: api.listSelector }));
vi.mock("@/lib/catalog-api", () => ({ fetchResourceForm: api.fetchResourceForm }));
vi.mock("@/lib/roles", async () => await import("../../../lib/roles"));
vi.mock("@/lib/selector-fields", async () => await import("../../../lib/selector-fields"));
vi.mock("@/components/ui", async () => await import("../../../components/ui"));

import ResourceFormPage from "./page";

async function renderPage(project = "alpha"): Promise<string> {
  const outer = ResourceFormPage({
    params: Promise.resolve({ type: "aws_instance" }),
    searchParams: Promise.resolve({ project }),
  }) as ReactElement<{ children: ReactElement }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

const member = (role: string) => ({ kind: "ok", project: { slug: "alpha", name: "Alpha", role }, projects: [] });
const target = { key: "uat", label: "UAT", environment: "uat", region_label: "mock", status: "ready" };
const form = {
  resource_type: "aws_instance",
  provider_version: "5.0.0",
  fields: [],
  unsupported_required: [],
};

beforeEach(() => {
  Object.values(api).forEach((mock) => mock.mockReset());
  api.resolveProject.mockResolvedValue(member("requester"));
  api.listTargets.mockResolvedValue({ ok: true, data: [target] });
  api.listSelector.mockResolvedValue({ ok: true, data: { options: [] } });
  api.fetchResourceForm.mockResolvedValue({ ok: true, data: form });
});

describe("catalog type page by direct URL", () => {
  it.each(["viewer", "auditor"])("is forbidden to a %s and does not read project targets or selectors", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = await renderPage();
    expect(html).toContain("FORBIDDEN create a change request");
    expect(html).not.toContain("RESOURCE FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
    expect(api.listSelector).not.toHaveBeenCalled();
  });

  it.each(["requester", "approver", "admin"])("still shows the form to a %s", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = await renderPage();
    expect(html).toContain("RESOURCE FORM");
    expect(html).not.toContain("FORBIDDEN");
    expect(api.listTargets).toHaveBeenCalledWith("alpha");
  });

  it("keeps an unknown project as not found, and reads nothing for the form", async () => {
    api.resolveProject.mockResolvedValue({ kind: "unknown", id: "nope", projects: [] });
    const html = await renderPage("nope");
    expect(html).toContain("UNKNOWN nope");
    expect(html).not.toContain("RESOURCE FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
  });

  it("shows the empty state and no form when the caller has no project", async () => {
    api.resolveProject.mockResolvedValue({ kind: "none", projects: [] });
    const html = await renderPage();
    expect(html).toContain("You are not in any project yet");
    expect(html).not.toContain("RESOURCE FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
    expect(api.listSelector).not.toHaveBeenCalled();
  });

  it("shows the unreachable error and no form when the API cannot be reached", async () => {
    api.resolveProject.mockResolvedValue({ kind: "unavailable" });
    const html = await renderPage();
    expect(html).toContain("The platform API is not reachable");
    expect(html).not.toContain("RESOURCE FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
    expect(api.listSelector).not.toHaveBeenCalled();
  });
});
