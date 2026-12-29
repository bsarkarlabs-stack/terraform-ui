import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { Notice } from "./FormState";
import { EnvironmentTargetForm, StackForm } from "./TargetForms";

// The forms call useRouter (for the background refresh). Static rendering has no app router, so it is stubbed here.
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: () => undefined }) }));

const target = { key: "uat-network", label: "UAT network", environment: "uat", region_label: "eu-west-2", status: "active" };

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
    expect(html).toMatch(option("production", "Production"));
    expect(html).toContain('for="et-region"');
    expect(html).toContain("Add environment target</button>");
    expect(html).not.toContain('role="alert"');
  });

  it("the account and environment choices come from the server data, never from the browser", () => {
    const html = renderToStaticMarkup(
      <EnvironmentTargetForm slug="payments" accounts={[{ label: "only-one", environment: "uat" }]} />,
    );
    expect(html).toMatch(option("only-one", "only-one"));
    expect(html).not.toContain('<option value="other-account"');
  });
});

describe("stack form states (GAP-2)", () => {
  it("empty: no environment target yet, and no form", () => {
    const html = renderToStaticMarkup(<StackForm slug="payments" targets={[]} />);
    expect(html).toContain("No environment target yet");
    expect(html).not.toContain('aria-label="Add stack"');
  });

  it("ready: the form lists the targets of the project with their environment", () => {
    const html = renderToStaticMarkup(<StackForm slug="payments" targets={[target]} />);
    expect(html).toContain('aria-label="Add stack"');
    expect(html).toMatch(option("uat-network", "UAT network \\(uat\\)"));
    expect(html).toContain('aria-describedby="sk-dir-hint"');
    expect(html).toContain("Add stack</button>");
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
