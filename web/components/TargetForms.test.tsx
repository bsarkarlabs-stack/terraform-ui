import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { Notice } from "./FormState";
import { EnvironmentTargetForm, StackForm } from "./TargetForms";

// The forms call useRouter (for the background refresh). Static rendering has no app router, so it is stubbed here.
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined }) }));
// The form module imports the server actions. Those actions load API clients that this static render does not need.
vi.mock("../lib/actions/targets", () => ({
  createTargetAction: vi.fn(),
  createStackAction: vi.fn(),
}));

const target = { key: "uat-network", label: "UAT network", environment: "uat", region_label: "eu-west-2", status: "active" };
const network = { source_dir: "network", label: "network", mapped_to: [] };

// React marks the first option of a select with selected="", so the check allows any attributes on the option.
function option(value: string, text: string): RegExp {
  return new RegExp(`<option value="${value}"[^>]*>${text}</option>`);
}

describe("environment target form states (GAP-2)", () => {
  it("empty: no AWS account reference yet, with a link to add one, and no form", () => {
    const html = renderToStaticMarkup(<EnvironmentTargetForm slug="payments" accounts={[]} />);
    expect(html).toContain("No AWS account reference yet");
    expect(html).toContain('href="/accounts?project=payments"');
    expect(html).not.toContain('aria-label="Add environment target"');
  });

  it("ready: the form offers the account references and the environments, each with a label", () => {
    const html = renderToStaticMarkup(
      <EnvironmentTargetForm slug="payments" accounts={[{ label: "uat-account", environment: "uat" }]} />,
    );
    expect(html).toContain('aria-label="Add environment target"');
    expect(html).toMatch(option("uat-account", "uat-account"));
    expect(html).toMatch(option("uat", "UAT"));
    expect(html).not.toMatch(option("production", "Production"));
    expect(html).toContain('for="et-key"');
    expect(html).toContain('for="et-region"');
    expect(html).toContain("Add environment target</button>");
    expect(html).not.toContain('role="alert"');
  });

  it("has a client-supplied key field and no state key field (GAP-1 contract)", () => {
    const html = renderToStaticMarkup(
      <EnvironmentTargetForm slug="payments" accounts={[{ label: "uat-account", environment: "uat" }]} />,
    );
    expect(html).toContain('for="et-key"');
    expect(html).toContain("cannot be changed later");
    expect(html).not.toContain("et-state");
    expect(html).not.toContain("State key reference");
  });

  it("the account and environment choices come from the server data, never from the browser", () => {
    const html = renderToStaticMarkup(
      <EnvironmentTargetForm slug="payments" accounts={[{ label: "only-one", environment: "uat" }]} />,
    );
    expect(html).toMatch(option("only-one", "only-one"));
    expect(html).not.toContain('<option value="other-account"');
  });

  it("does not offer a failed or disabled account, and shows the missing-pair empty state when none remain", () => {
    const html = renderToStaticMarkup(
      <EnvironmentTargetForm
        slug="payments"
        accounts={[
          { label: "failed-account", environment: "uat", connection_status: "failed", status: "active" },
          { label: "disabled-account", environment: "uat", connection_status: "unverified", status: "disabled" },
        ]}
      />,
    );
    expect(html).toContain("No available AWS account and environment pair");
    expect(html).not.toContain('aria-label="Add environment target"');
    expect(html).not.toContain("failed-account");
  });

  it("with a staging account, the environment control offers Staging and not Production", () => {
    const html = renderToStaticMarkup(
      <EnvironmentTargetForm slug="payments" accounts={[{ label: "staging-account", environment: "staging" }]} />,
    );
    expect(html).toMatch(option("staging", "Staging"));
    expect(html).not.toMatch(option("production", "Production"));
    expect(html).not.toMatch(option("uat", "UAT"));
  });
});

describe("stack form states (GAP-2)", () => {
  it("empty: no environment target yet, and no form", () => {
    const html = renderToStaticMarkup(<StackForm slug="payments" targets={[]} />);
    expect(html).toContain("No environment target yet");
    expect(html).not.toContain('aria-label="Add stack"');
  });

  it("ready: the form lists the targets of the project with their environment", () => {
    const html = renderToStaticMarkup(<StackForm slug="payments" targets={[target]} detected={[network]} />);
    expect(html).toContain('aria-label="Add stack"');
    expect(html).toMatch(option("uat-network", "UAT network \\(uat\\)"));
    expect(html).toContain('aria-describedby="sk-dir-hint"');
    expect(html).toContain("Add stack</button>");
  });

  it("offers the detected stack folders as a choice, not a typed path", () => {
    const html = renderToStaticMarkup(
      <StackForm
        slug="payments"
        targets={[target]}
        detected={[
          { source_dir: ".", label: "Repository root", mapped_to: [] },
          { source_dir: "app", label: "app", mapped_to: ["uat-network"] },
        ]}
      />,
    );
    expect(html).toContain('<select id="sk-dir"');
    expect(html).toMatch(option(".", "Repository root"));
    expect(html).toMatch(option("app", "app \\(already mapped to uat-network\\)"));
    expect(html).not.toContain('<input id="sk-dir"');
  });

  it("no detected stack: shows the guidance with the layouts and steps, and no form", () => {
    const html = renderToStaticMarkup(
      <StackForm
        slug="payments"
        targets={[target]}
        detected={[]}
        guidance={{
          reason: "No Terraform stack was found in the configured source.",
          layouts: [{ name: "Repository root", example: "main.tf" }],
          steps: ["Save the Terraform files in the source."],
        }}
      />,
    );
    expect(html).toContain('role="note"');
    expect(html).toContain("No Terraform stack was found in the configured source.");
    expect(html).toContain("<code>main.tf</code>");
    expect(html).toContain("Save the Terraform files in the source.");
    expect(html).not.toContain('aria-label="Add stack"');
  });

  it("has no name field, and offers an optional repository with 'No repository' first", () => {
    const html = renderToStaticMarkup(
      <StackForm
        slug="payments"
        targets={[target]}
        detected={[network]}
        repositories={[{ label: "platform-terraform" }]}
      />,
    );
    expect(html).not.toContain('for="sk-name"');
    expect(html).toContain('for="sk-repo"');
    expect(html).toContain('for="sk-depends"');
    expect(html).toMatch(option("", "No repository"));
    expect(html).toMatch(option("platform-terraform", "platform-terraform"));
  });

  it("with no repositories listed, only the 'No repository' choice is offered", () => {
    const html = renderToStaticMarkup(<StackForm slug="payments" targets={[target]} detected={[network]} />);
    expect(html).toMatch(option("", "No repository"));
    expect(html).not.toContain('<option value="platform-terraform"');
  });
});

describe("result notices (GAP-2 error and success states)", () => {
  it("shows an error as an alert with the given text", () => {
    const html = renderToStaticMarkup(<Notice message="Use a plain branch name." success={null} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain("Use a plain branch name.");
  });

  it("shows success as a status message", () => {
    const html = renderToStaticMarkup(<Notice message={null} success="Stack added." />);
    expect(html).toContain('role="status"');
    expect(html).toContain("Stack added.");
  });

  it("shows nothing when there is no result yet", () => {
    expect(renderToStaticMarkup(<Notice message={null} success={null} />)).toBe("");
  });
});
