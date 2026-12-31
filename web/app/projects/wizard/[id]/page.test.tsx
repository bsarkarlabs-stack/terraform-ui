import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

const api = vi.hoisted(() => ({
  getDraft: vi.fn(),
  getWizardMeta: vi.fn(),
  getMe: vi.fn(),
  featureEnabled: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ui", async () => await import("../../../../components/ui"));
vi.mock("@/components/project-wizard/ProjectWizard", () => ({
  ProjectWizard: () => <form>WIZARD FORM</form>,
}));
vi.mock("@/lib/api/project-drafts", () => ({ getDraft: api.getDraft, getWizardMeta: api.getWizardMeta }));
vi.mock("@/lib/api/projects", () => ({ getMe: api.getMe }));
vi.mock("@/lib/features", () => ({ featureEnabled: api.featureEnabled }));

import ResumeWizardPage from "./page";

const META = { steps: [], mandatory_tags: [], fixed_values: {}, providers: [] };

async function renderResume(): Promise<string> {
  const outer = ResumeWizardPage({ params: Promise.resolve({ id: "d1" }) }) as ReactElement<{
    children: ReactElement<{ params: Promise<{ id: string }> }>;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

describe("resume wizard page", () => {
  beforeEach(() => {
    api.featureEnabled.mockResolvedValue(true);
    api.getWizardMeta.mockResolvedValue({ ok: true, data: META });
    api.getMe.mockResolvedValue({ ok: true, data: { platform_admin: false } });
  });

  it("shows the form for a draft that has not created its project", async () => {
    api.getDraft.mockResolvedValue({
      ok: true,
      data: { id: "d1", name: "Payments", step: 2, status: "draft", project_slug: null, payload: {}, updated_at: "" },
    });
    const html = await renderResume();
    expect(html).toContain("WIZARD FORM");
    expect(html).toContain("Step 2 of 9");
  });

  it("shows the created project instead of an editable form once the draft created it", async () => {
    api.getDraft.mockResolvedValue({
      ok: true,
      data: { id: "d1", name: "Payments", step: 9, status: "created", project_slug: "payments-uat", payload: {}, updated_at: "" },
    });
    const html = await renderResume();
    expect(html).not.toContain("WIZARD FORM");
    expect(html).toContain("read-only");
    expect(html).toContain("/projects/payments-uat?project=payments-uat");
  });
});
