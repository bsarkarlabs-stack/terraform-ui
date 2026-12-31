import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactNode } from "react";

const api = vi.hoisted(() => ({
  featureEnabled: vi.fn(),
  getProject: vi.fn(),
  getActivationPreview: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("NOT_FOUND");
  },
}));
vi.mock("@/components/ApiStates", () => ({
  ForbiddenState: ({ what }: { what: string }) => <p>FORBIDDEN {what}</p>,
}));
vi.mock("@/components/ui", async () => await import("../../../../components/ui"));
vi.mock("@/lib/features", () => ({ featureEnabled: api.featureEnabled }));
vi.mock("@/lib/api/projects", () => ({ getProject: api.getProject }));
vi.mock("@/lib/project-activation", async () => ({
  ...(await vi.importActual<typeof import("../../../../lib/project-activation")>("../../../../lib/project-activation")),
  getActivationPreview: api.getActivationPreview,
}));
vi.mock("./actions", () => ({ activateTargetsAction: vi.fn() }));
// vitest has no "@/" alias in this repo (tsconfig has it). The form's shared submit helpers are stubbed here.
vi.mock("@/components/FormState", () => ({
  Notice: () => null,
  useSubmit: () => ({ pending: false, message: null, success: null, run: async () => undefined }),
}));

import ProjectActivationPage from "./page";

const routing = {
  project_slug: "acme-a",
  digest: "a".repeat(64),
  routes: [
    {
      target_key: "unified-uat",
      target_label: "Unified UAT",
      environment: "uat",
      stack_source_dir: "stacks/ec2",
      state_key_ref: "state-ec2",
      repository_label: "platform-repo",
      status: "routable",
      reason: null,
    },
    {
      target_key: "fixture-uat",
      target_label: "Fixture",
      environment: "uat",
      stack_source_dir: "stacks/ec2",
      state_key_ref: null,
      repository_label: "platform-repo",
      status: "blocked",
      reason: "This target is a fixture or simulated target. A fixture can never be activated as a live target.",
    },
  ],
  changes: [],
  changes_total: 0,
  eligible_target_keys: ["unified-uat"],
  active_target_keys: [],
  stale_activation: false,
};

async function render(): Promise<string> {
  const content = await ProjectActivationPage({ params: Promise.resolve({ id: "acme-a" }) });
  return renderToStaticMarkup(content as Parameters<typeof renderToStaticMarkup>[0]);
}

beforeEach(() => {
  vi.clearAllMocks();
  api.featureEnabled.mockResolvedValue(true);
  api.getProject.mockResolvedValue({ ok: true, data: { slug: "acme-a", name: "Acme", role: "admin" } });
  api.getActivationPreview.mockResolvedValue({ ok: true, data: routing });
});

describe("project activation page", () => {
  it("is a real 404 with the flag off, and no routing is loaded", async () => {
    api.featureEnabled.mockResolvedValue(false);
    await expect(render()).rejects.toThrow("NOT_FOUND");
    expect(api.getActivationPreview).not.toHaveBeenCalled();
  });

  it("shows the routing preview and a keyboard-usable form to a project admin", async () => {
    const html = await render();
    expect(html).toContain("Routing preview");
    expect(html).toContain("stacks/ec2, repository platform-repo");
    expect(html).toContain("Blocked: This target is a fixture or simulated target.");
    expect(html).toContain('type="checkbox"');
    expect(html).toContain('value="unified-uat"');
    expect(html).not.toContain('value="fixture-uat"');
  });

  it("refuses a member who is not a project admin, without loading the routing", async () => {
    api.getProject.mockResolvedValue({ ok: true, data: { slug: "acme-a", name: "Acme", role: "requester" } });
    const html = await render();
    expect(html).toContain("FORBIDDEN activate the targets of this project");
    expect(api.getActivationPreview).not.toHaveBeenCalled();
  });

  it("uses a fixed error when the preview cannot be loaded", async () => {
    api.getActivationPreview.mockResolvedValue({ ok: false, kind: "unavailable" });
    const html = await render();
    expect(html).toContain("The routing preview could not be loaded");
  });
});
