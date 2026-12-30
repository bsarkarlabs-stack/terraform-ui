import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { DRAFT_FORBIDDEN } from "../lib/onboarding";
import { OnboardingDraftForm } from "./OnboardingDraftForm";

vi.mock("@/app/onboarding/actions", () => ({
  saveOnboardingDraftAction: vi.fn(),
  cancelOnboardingDraftAction: vi.fn(),
}));

const initial = { name: "Demo", description: "Notes", version: 1 };

describe("OnboardingDraftForm (T-K01)", () => {
  it("shows the draft form with required name, save and cancel for a project admin", () => {
    const html = renderToStaticMarkup(<OnboardingDraftForm slug="demo" initial={initial} canEdit />);
    expect(html).toContain('aria-label="Onboarding draft"');
    expect(html).toContain("Draft name");
    expect(html).toContain("Save draft");
    expect(html).toContain("Cancel draft");
    expect(html).toContain("Demo");
  });

  it("hides the form and states the role refusal when the caller cannot edit", () => {
    const html = renderToStaticMarkup(<OnboardingDraftForm slug="demo" initial={initial} canEdit={false} />);
    expect(html).not.toContain('aria-label="Onboarding draft"');
    expect(html).toContain(DRAFT_FORBIDDEN);
    expect(html).toContain("Demo");
  });
});
