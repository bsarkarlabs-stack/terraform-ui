import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
// The page imports through the "@/" alias, which vitest does not resolve here. The same mocks map it to the real files.
vi.mock("@/components/OwnerSettings", async () => await import("./OwnerSettings"));
vi.mock("@/components/ui", async () => await import("./ui"));
vi.mock("@/lib/owner-placeholders", async () => await import("../lib/owner-placeholders"));

import SettingsPage from "../app/settings/page";
import {
  loadOwnerPlaceholders,
  OWNER_PLACEHOLDER_FIXTURE,
  PLACEHOLDER_BADGE,
  type OwnerPlaceholderLoad,
} from "../lib/owner-placeholders";
import { OwnerSettings } from "./OwnerSettings";

const BADGE_HTML = `<span class="tag mock">${PLACEHOLDER_BADGE}</span>`;

function load(overrides: Partial<OwnerPlaceholderLoad["values"]>): OwnerPlaceholderLoad {
  return { source: "fixture", values: { ...OWNER_PLACEHOLDER_FIXTURE, ...overrides } };
}

function countOf(html: string, needle: string): number {
  return html.split(needle).length - 1;
}

// DEV-15 Settings view: every placeholder shows its badge, the approver warning, and the empty states.
describe("OwnerSettings placeholders", () => {
  it("renders the badge next to each of the six owner-level facts", () => {
    const html = renderToStaticMarkup(<OwnerSettings load={loadOwnerPlaceholders()} />);
    expect(countOf(html, BADGE_HTML)).toBe(6);
    for (const id of ["owner-idp", "owner-teams", "owner-github", "owner-membership", "owner-approvers", "owner-automation"]) {
      expect(html).toMatch(new RegExp(`<h2 id="${id}">[^<]*<span class="tag mock">${PLACEHOLDER_BADGE}</span></h2>`));
    }
  });

  it("shows the fixture values exactly as the fixture holds them", () => {
    const html = renderToStaticMarkup(<OwnerSettings load={loadOwnerPlaceholders()} />);
    expect(html).toContain(OWNER_PLACEHOLDER_FIXTURE.idpName);
    expect(html).toContain(OWNER_PLACEHOLDER_FIXTURE.automationRepository);
    for (const team of OWNER_PLACEHOLDER_FIXTURE.teamRoster) expect(html).toContain(team);
    for (const login of OWNER_PLACEHOLDER_FIXTURE.githubLogins) expect(html).toContain(login);
    for (const approver of OWNER_PLACEHOLDER_FIXTURE.approvers) expect(html).toContain(approver);
  });

  it("does not show the approver warning when there are two approvers", () => {
    const html = renderToStaticMarkup(<OwnerSettings load={loadOwnerPlaceholders()} />);
    expect(html).not.toContain("alert warn");
    expect(html).not.toContain("At least 2 approvers are required");
  });

  it("shows a warning when the approver list has one item", () => {
    const html = renderToStaticMarkup(
      <OwnerSettings load={load({ approvers: ["placeholder-approver-1"] })} />,
    );
    expect(html).toContain('class="alert warn"');
    expect(html).toContain("At least 2 approvers are required; 1 listed. Owner to confirm.");
    expect(html).toContain("placeholder-approver-1");
  });

  it("shows a warning with an empty state when the approver list is empty", () => {
    const html = renderToStaticMarkup(<OwnerSettings load={load({ approvers: [] })} />);
    expect(html).toContain("At least 2 approvers are required; none listed. Owner to confirm.");
    expect(html).toContain("No approvers listed yet.");
  });

  it("shows the empty states for the team roster, GitHub logins and membership", () => {
    const html = renderToStaticMarkup(
      <OwnerSettings load={load({ teamRoster: [], githubLogins: [], membership: [] })} />,
    );
    expect(html).toContain("No teams listed yet.");
    expect(html).toContain("No GitHub logins listed yet.");
    expect(html).toContain("No members listed yet.");
    expect(html).not.toContain("<table");
    // Each fact keeps its badge even when it is empty.
    expect(countOf(html, BADGE_HTML)).toBe(6);
  });

  it("shows the membership table with login and role when members exist", () => {
    const html = renderToStaticMarkup(<OwnerSettings load={loadOwnerPlaceholders()} />);
    expect(html).toContain("<th>GitHub login</th>");
    expect(html).toContain("<td>placeholder-github-user-1</td><td>admin</td>");
  });

  it("names the source of the values so the fallback is never silent", () => {
    const html = renderToStaticMarkup(<OwnerSettings load={loadOwnerPlaceholders()} />);
    expect(html).toContain("from the fixture source");
  });

  it("offers no sign-in control, because company SSO is deferred", () => {
    const html = renderToStaticMarkup(<OwnerSettings load={loadOwnerPlaceholders()} />);
    expect(html).not.toContain("<button");
    expect(html).not.toMatch(/sign in|log in|login with/i);
  });
});

describe("Settings page", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the Settings heading and the placeholder view without any network call", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const html = renderToStaticMarkup(<SettingsPage />);
    expect(html).toContain("<h1>Settings");
    expect(countOf(html, BADGE_HTML)).toBe(6);
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});

describe("loadOwnerPlaceholders", () => {
  it("returns the fixture and marks its source as fixture", () => {
    const result = loadOwnerPlaceholders();
    expect(result.source).toBe("fixture");
    expect(result.values).toEqual(OWNER_PLACEHOLDER_FIXTURE);
  });

  it("returns copies, so a caller cannot change the fixture", () => {
    const result = loadOwnerPlaceholders();
    result.values.approvers.push("placeholder-approver-3");
    result.values.membership[0].role = "changed";
    expect(OWNER_PLACEHOLDER_FIXTURE.approvers).toHaveLength(2);
    expect(OWNER_PLACEHOLDER_FIXTURE.membership[0].role).toBe("admin");
  });
});
