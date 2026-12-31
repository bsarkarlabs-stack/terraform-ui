// A01: the API banner states facts only. No sidebar item carries a Pending marker, so the banner must not claim one.
import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

const api = vi.hoisted(() => ({ listProjects: vi.fn() }));

vi.mock("@/components/ProjectSwitcher", () => ({ ProjectSwitcher: () => null }));
vi.mock("@/lib/api/projects", () => ({ listProjects: api.listProjects }));

import { ApiBanner } from "./LayoutData";

describe("API banner (A01)", () => {
  it("does not claim that Pending items are marked", async () => {
    api.listProjects.mockResolvedValueOnce({ ok: true, data: [] });
    const html = renderToStaticMarkup(await ApiBanner());
    expect(html).toContain("Connected to the platform API.");
    expect(html).toContain("Pages with placeholder or mock data are labelled Mock data.");
    expect(html).not.toContain("Pending");
  });

  it("says the platform API is not reachable when the list cannot load", async () => {
    api.listProjects.mockResolvedValueOnce({ ok: false, kind: "unavailable" });
    const html = renderToStaticMarkup(await ApiBanner());
    expect(html).toContain("The platform API is not reachable.");
  });
});
