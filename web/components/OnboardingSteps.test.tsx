import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { PENDING_INTEGRATIONS } from "../lib/onboarding";
import { OnboardingProgress, PendingIntegrations } from "./OnboardingSteps";

// T-K-03: the wizard shows each step with its real status, and lists the steps without an endpoint as pending,
// never as done. These render checks cover the markup; the step logic is tested in lib/onboarding.test.ts.
describe("OnboardingProgress (T-K-03)", () => {
  it("marks the current step with aria-current and the earlier steps as done", () => {
    const html = renderToStaticMarkup(<OnboardingProgress current="members" />);
    expect(html).toContain('aria-label="Onboarding steps"');
    expect(html).toMatch(/<li>1\. Create project <span class="tag">Done<\/span><\/li>/);
    expect(html).toMatch(/<li aria-current="step">2\. Add members <span class="tag">Current<\/span><\/li>/);
    expect(html).toMatch(/<li>3\. Connect target and stack <span class="tag">Not started<\/span><\/li>/);
  });

  it("shows the first step as current when the wizard starts", () => {
    const html = renderToStaticMarkup(<OnboardingProgress current="project" />);
    expect(html).toMatch(/<li aria-current="step">1\. Create project <span class="tag">Current<\/span><\/li>/);
    expect(html).not.toContain("Done");
  });
});

describe("PendingIntegrations (T-K-03)", () => {
  it("lists every pending step with the Pending tag and never with Done", () => {
    const html = renderToStaticMarkup(<PendingIntegrations />);
    expect(html).toContain("Pending integration");
    for (const item of PENDING_INTEGRATIONS) {
      expect(html).toContain(item.title);
      expect(html).toContain(item.reason);
    }
    expect(html.match(/class="tag">Pending</g)?.length).toBe(PENDING_INTEGRATIONS.length);
    expect(html).not.toContain("Done");
  });
});
