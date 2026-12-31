// A01: the catalog page's API-unavailable copy, and the Clear search link when a discovered search has no match.
// fetchCatalog is faked at the module boundary. The page's own render and the real view rules are used.
import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactNode } from "react";

const api = vi.hoisted(() => ({ fetchCatalog: vi.fn() }));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/lib/catalog-api", () => ({ fetchCatalog: api.fetchCatalog }));
vi.mock("@/lib/catalog-view", async () => await import("../../lib/catalog-view"));

import CatalogPage from "./page";

// The page wraps its data in Suspense. The inner async component is called directly, then rendered.
async function render(searchParams: { state?: string; q?: string }) {
  const outer = CatalogPage({ searchParams: Promise.resolve(searchParams) }) as unknown as {
    props: { children: { type: (props: unknown) => Promise<ReactNode>; props: unknown } };
  };
  const inner = outer.props.children;
  return renderToStaticMarkup(<>{await inner.type(inner.props)}</>);
}

const discovered = {
  resource_type: "aws_vpc",
  state: "discovered",
  description: "A VPC",
  required: [],
  argument_count: 1,
  nested_block_count: 0,
};

describe("Catalog page (A01)", () => {
  it("shows the platform unreachable message without developer steps", async () => {
    api.fetchCatalog.mockResolvedValueOnce({ ok: false, kind: "unavailable", status: 503 });
    const html = await render({});
    expect(html).toContain("The platform API is not reachable. Try again in a moment.");
    expect(html).not.toContain("docker compose");
    expect(html).not.toContain("HTTP 503");
  });

  it("offers Clear search when a discovered search has no match", async () => {
    api.fetchCatalog.mockResolvedValueOnce({
      ok: true,
      data: { provider_version: "6.0.0", items: [discovered] },
    });
    const html = await render({ state: "discovered", q: "zzz" });
    expect(html).toContain("Nothing to show in this view.");
    expect(html).toContain('href="/catalog?state=discovered"');
    expect(html).toContain("Clear search");
  });

  it("does not offer Clear search when there is no query", async () => {
    api.fetchCatalog.mockResolvedValueOnce({
      ok: true,
      data: { provider_version: "6.0.0", items: [] },
    });
    const html = await render({ state: "discovered" });
    expect(html).toContain("Nothing to show in this view.");
    expect(html).not.toContain("Clear search");
  });
});
