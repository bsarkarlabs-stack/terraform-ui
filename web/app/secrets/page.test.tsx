import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

const api = vi.hoisted(() => ({
  resolveProject: vi.fn(),
  featureEnabled: vi.fn(),
  listSecrets: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/components/ApiStates", () => ({
  UnknownOrForbidden: ({ id }: { id: string }) => <p>UNKNOWN {id}</p>,
}));
vi.mock("@/lib/project-session", () => ({ resolveProject: api.resolveProject }));
vi.mock("@/lib/features", () => ({ featureEnabled: api.featureEnabled }));
vi.mock("@/lib/api/secrets", () => ({ listSecrets: api.listSecrets }));
vi.mock("./SecretWriteForm", () => ({ SecretWriteForm: () => <form>SECRET WRITE FORM</form> }));

import SecretsPage from "./page";

async function renderSecrets(): Promise<string> {
  const outer = SecretsPage({ searchParams: Promise.resolve({ project: "demo" }) }) as ReactElement<{
    children: ReactElement<{ searchParams: Promise<{ project?: string }> }>;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

describe("secrets page", () => {
  beforeEach(() => {
    api.resolveProject.mockResolvedValue({
      kind: "ok",
      project: { slug: "demo", name: "Demo" },
      projects: [{ slug: "demo", name: "Demo" }],
    });
    api.listSecrets.mockResolvedValue({ ok: true, data: [{ name: "db", fingerprint: "deadbeef" }] });
  });

  it("shows no write form when secret_input is off", async () => {
    api.featureEnabled.mockResolvedValue(false);
    const html = await renderSecrets();
    expect(html).not.toContain("SECRET WRITE FORM");
    expect(html).toContain("Secret input is off");
  });

  it("shows each reference with its fingerprint and a redacted value cell in the UI", async () => {
    api.featureEnabled.mockResolvedValue(true);
    const html = await renderSecrets();
    expect(html).toContain("Secret references");
    expect(html).toContain("<code>db</code>");
    expect(html).toContain('aria-label="Value redacted"');
    expect(html).toContain("Redacted: never shown");
  });

  it("shows the fingerprint and never a secret value when secret_input is on", async () => {
    api.featureEnabled.mockResolvedValue(true);
    const html = await renderSecrets();
    expect(html).toContain("SECRET WRITE FORM");
    expect(html).toContain("deadbeef");
    expect(html).not.toContain("sentinel-value");
  });
});
