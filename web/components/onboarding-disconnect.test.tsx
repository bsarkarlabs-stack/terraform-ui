import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined }) }));
vi.mock("@/app/onboarding/actions", () => ({ disconnectConnectionAction: vi.fn() }));

import { OnboardingDisconnect } from "./onboarding-disconnect";

const REFS = [
  { kind: "git", label: "app-repo", reference: "repo-ref-one" },
  { kind: "aws", label: "prod-read", reference: "role-ref-one" },
];

describe("OnboardingDisconnect (K05)", () => {
  it("shows one Disconnect control per saved reference, by name", () => {
    const html = renderToStaticMarkup(<OnboardingDisconnect slug="demo" refs={REFS} />);
    expect(html).toContain("Disconnect app-repo");
    expect(html).toContain("Disconnect prod-read");
    expect(html).toContain("repo-ref-one");
  });

  it("empty: says no reference is saved and shows no control", () => {
    const html = renderToStaticMarkup(<OnboardingDisconnect slug="demo" refs={[]} />);
    expect(html).toContain("No connection references are saved for this project.");
    expect(html).not.toContain("<button");
  });

  it("does not show a secret or account value, only the reference name", () => {
    const html = renderToStaticMarkup(<OnboardingDisconnect slug="demo" refs={REFS} />);
    expect(html).not.toMatch(/AKIA|secret|password/i);
  });
});
