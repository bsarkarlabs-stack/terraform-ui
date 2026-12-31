import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

let pathname = "/";
let query: string | null = null;

vi.mock("next/navigation", () => ({
  usePathname: () => pathname,
  useSearchParams: () => ({ get: (key: string) => (key === "project" ? query : null) }),
}));

vi.mock("@/lib/projects", () => ({
  selectedProjectId: (path: string, value: string | null) => {
    if (path.startsWith("/projects/")) {
      const fromPath = path.split("/")[2];
      if (fromPath && fromPath !== "new") return fromPath;
    }
    return value && value !== "" ? value : null;
  },
  projectHref: (path: string, projectId: string | null) => {
    if (!projectId) return path;
    const separator = path.includes("?") ? "&" : "?";
    return `${path}${separator}project=${encodeURIComponent(projectId)}`;
  },
}));

import { Nav } from "./Nav";

function render(path: string, project: string | null) {
  pathname = path;
  query = project;
  return renderToStaticMarkup(<Nav />);
}

describe("Nav agent link (E.20 agent views)", () => {
  it("links the Agents page inside the Changes section", () => {
    const html = render("/", "alpha");
    expect(html).toContain(">Agents</a>");
    expect(html).toContain('href="/agents?project=alpha"');
  });

  it("marks the Agents link as the current page on /agents only", () => {
    const onAgents = render("/agents", "alpha");
    expect(onAgents).toMatch(/aria-current="page"[^>]*>Agents</);

    const elsewhere = render("/requests", "alpha");
    expect(elsewhere).not.toMatch(/aria-current="page"[^>]*>Agents</);
  });

  it("keeps the Agents link without a project query when no project is selected", () => {
    const html = render("/", null);
    expect(html).toContain('href="/agents"');
  });
});

describe("Nav owner settings (A01)", () => {
  it("lists Owner settings in the Admin section, linked to /settings", () => {
    const html = render("/", "alpha");
    expect(html.indexOf("Admin")).toBeGreaterThan(-1);
    expect(html.indexOf("Admin")).toBeLessThan(html.indexOf("Owner settings"));
    expect(html).toMatch(/href="\/settings"[^>]*>Owner settings</);
  });
});
