import { mkdirSync } from "node:fs";
import { join, resolve } from "node:path";
import type { Page } from "@playwright/test";

export const API_URL = process.env.E2E_API_URL ?? "http://127.0.0.1:18000";
export const PROJECT = "proj-demo";

// Screenshots of every connected page go here. The folder is git-ignored.
export const SHOTS = resolve(__dirname, "..", "..", "work", "screenshots");
mkdirSync(SHOTS, { recursive: true });

export function shotPath(name: string): string {
  return join(SHOTS, `${name}.png`);
}

// Every connected page in Stage C, with the project it needs.
export const CONNECTED_PAGES: { name: string; path: string }[] = [
  { name: "dashboard", path: `/?project=${PROJECT}` },
  { name: "projects", path: "/projects" },
  { name: "project-new", path: "/projects/new" },
  { name: "project-overview", path: `/projects/${PROJECT}` },
  { name: "project-settings", path: `/projects/${PROJECT}/settings` },
  { name: "requests", path: `/requests?project=${PROJECT}` },
  { name: "request-new", path: `/requests/new?project=${PROJECT}` },
  { name: "request-detail", path: `/requests/req-0101?project=${PROJECT}` },
  { name: "request-diff", path: `/requests/req-0101/diff?project=${PROJECT}` },
  { name: "request-plan", path: `/requests/req-0101/plan?project=${PROJECT}` },
  { name: "catalog", path: "/catalog" },
  { name: "catalog-subnet", path: `/catalog/subnet?project=${PROJECT}` },
  { name: "catalog-instance", path: "/catalog/aws_instance" },
  { name: "accounts", path: `/accounts?project=${PROJECT}` },
  { name: "environments", path: `/environments?project=${PROJECT}` },
  { name: "users", path: `/users?project=${PROJECT}` },
  { name: "integrations", path: `/integrations?project=${PROJECT}` },
  { name: "inventory", path: `/inventory?project=${PROJECT}` },
  { name: "deployments", path: `/deployments?project=${PROJECT}` },
  { name: "secrets", path: `/secrets?project=${PROJECT}` },
  { name: "audit", path: `/audit?project=${PROJECT}` },
];

// True when the page-level layout is wider than the window (the page itself scrolls sideways).
export async function hasPageHorizontalScroll(page: Page): Promise<boolean> {
  return page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
}
