import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { WizardMeta } from "@/lib/api/project-drafts";
import { ProjectWizard } from "./ProjectWizard";

vi.mock("@/app/projects/wizard/actions", () => ({
  saveDraftAction: vi.fn(),
  validateDraftAction: vi.fn(),
  createProjectAction: vi.fn(),
}));

const META: WizardMeta = {
  steps: [
    { step: 1, title: "Project information and mandatory tags", validated: true },
    { step: 2, title: "Git repository and branch", validated: true },
    { step: 3, title: "Cloud account integration", validated: false },
    { step: 4, title: "Environment configuration", validated: false },
    { step: 5, title: "Terraform configuration and code discovery", validated: true },
    { step: 6, title: "Cursor and MCP integration", validated: false },
    { step: 7, title: "Team and access management", validated: false },
    { step: 8, title: "Automation and governance", validated: false },
    { step: 9, title: "Review and validation", validated: true },
  ],
  mandatory_tags: ["Project", "Environment", "Owner", "CostCenter"],
  fixed_values: { Environment: ["dev", "uat", "staging", "production"] },
  providers: ["github", "gitlab", "bitbucket", "azure_devops"],
};

describe("ProjectWizard (first step, no draft)", () => {
  const html = renderToStaticMarkup(<ProjectWizard draft={null} meta={META} canCreate={false} />);

  it("shows all nine steps with their titles", () => {
    for (const step of META.steps) {
      expect(html).toContain(step.title);
    }
    expect(html).toContain("9. Review and validation");
  });

  it("uses the mandatory tag list from the server, not a copy in the UI", () => {
    for (const tag of META.mandatory_tags) {
      expect(html).toContain(`>${tag}<`);
    }
  });

  it("never shows an asterisk on a field, and marks optional fields", () => {
    expect(html).not.toContain("*");
    expect(html).toContain("Draft name (Optional)");
    expect(html).toContain("Description (Optional)");
  });

  it("does not offer Create project before a draft is saved and checked", () => {
    expect(html).not.toContain("Create project");
    expect(html).toContain("Save draft");
    expect(html).toContain("Check draft");
  });
});

describe("ProjectWizard (step 5, terraform folder)", () => {
  const draft = {
    id: "00000000-0000-4000-8000-000000000001",
    name: "",
    step: 5,
    status: "draft",
    project_slug: null,
    payload: {},
    updated_at: "2027-01-01T00:00:00Z",
  };
  const html = renderToStaticMarkup(<ProjectWizard draft={draft} meta={META} canCreate={false} />);

  it("marks the terraform and modules folders as optional, with no asterisk", () => {
    expect(html).toContain("Terraform folder (Optional)");
    expect(html).toContain("Modules folder (Optional)");
    expect(html).not.toContain("*");
  });

  it("does not claim that stack folders are scanned in this step", () => {
    expect(html).toContain("does not scan the repository");
  });
});
