import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

// T-C03: /catalog/subnet by direct URL. A viewer or auditor gets the forbidden state and no form.
// canCreateRequest is the real rule. The form and API reads are faked.

const api = vi.hoisted(() => ({
  resolveProject: vi.fn(),
  listTargets: vi.fn(),
  listVpcs: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ApiStates", () => ({
  ForbiddenState: ({ what }: { what: string }) => <p>FORBIDDEN {what}</p>,
  UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p>,
}));
vi.mock("@/components/SubnetForm", () => ({ SubnetForm: () => <form>SUBNET FORM</form> }));
vi.mock("@/components/ChoiceGate", () => ({
  ChoiceGate: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));
vi.mock("@/lib/project-session", () => ({ resolveProject: api.resolveProject }));
vi.mock("@/lib/api/projects", () => ({ listTargets: api.listTargets }));
vi.mock("@/lib/api/subnets", () => ({ listVpcs: api.listVpcs }));
vi.mock("@/lib/network-target", async () => await import("../../../lib/network-target"));
vi.mock("@/lib/roles", async () => await import("../../../lib/roles"));
vi.mock("@/components/ui", async () => await import("../../../components/ui"));

import SubnetFormPage from "./page";

async function renderPage(project = "alpha"): Promise<string> {
  const outer = SubnetFormPage({ searchParams: Promise.resolve({ project }) }) as ReactElement<{
    children: ReactElement;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

const member = (role: string) => ({ kind: "ok", project: { slug: "alpha", name: "Alpha", role }, projects: [] });
const target = { key: "uat", label: "UAT", environment: "uat", region_label: "mock", status: "ready" };

beforeEach(() => {
  api.resolveProject.mockReset();
  api.listTargets.mockReset();
  api.listVpcs.mockReset();
  api.resolveProject.mockResolvedValue(member("requester"));
  api.listTargets.mockResolvedValue({ ok: true, data: [target] });
  api.listVpcs.mockResolvedValue({ ok: true, data: [{ id: "vpc-mock-01", name: "mock", cidr: "10.0.0.0/16" }] });
});

describe("catalog subnet page by direct URL", () => {
  it.each(["viewer", "auditor"])("is forbidden to a %s and reads nothing for the form", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = await renderPage();
    expect(html).toContain("FORBIDDEN create a change request");
    expect(html).not.toContain("SUBNET FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
    expect(api.listVpcs).not.toHaveBeenCalled();
  });

  it.each(["requester", "approver", "admin"])("still shows the form to a %s", async (role) => {
    api.resolveProject.mockResolvedValue(member(role));
    const html = await renderPage();
    expect(html).toContain("SUBNET FORM");
    expect(html).not.toContain("FORBIDDEN");
    expect(api.listTargets).toHaveBeenCalledWith("alpha");
  });

  it("keeps an unknown project as not found, and reads nothing for the form", async () => {
    api.resolveProject.mockResolvedValue({ kind: "unknown", id: "nope", projects: [] });
    const html = await renderPage("nope");
    expect(html).toContain("UNKNOWN nope");
    expect(html).not.toContain("SUBNET FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
  });

  it("shows the empty state and no form when the caller has no project", async () => {
    api.resolveProject.mockResolvedValue({ kind: "none", projects: [] });
    const html = await renderPage();
    expect(html).toContain("You are not in any project yet");
    expect(html).not.toContain("SUBNET FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
    expect(api.listVpcs).not.toHaveBeenCalled();
  });

  it("shows the unreachable error and no form when the API cannot be reached", async () => {
    api.resolveProject.mockResolvedValue({ kind: "unavailable" });
    const html = await renderPage();
    expect(html).toContain("The platform API is not reachable");
    expect(html).not.toContain("SUBNET FORM");
    expect(api.listTargets).not.toHaveBeenCalled();
    expect(api.listVpcs).not.toHaveBeenCalled();
  });
});
