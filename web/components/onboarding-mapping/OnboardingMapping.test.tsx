import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { OnboardingMapping } from "./OnboardingMapping";
import type { MappingTarget } from "./mapping-rules";

const uat: MappingTarget = { key: "uat-network", label: "UAT network", environment: "uat", region_label: "eu-west-2" };
const prod: MappingTarget = { key: "prod-network", label: "Prod network", environment: "production", region_label: "eu-west-2" };
const accounts = [{ label: "uat-account", environment: "uat", status: "active", connection_status: "verified" }];

function render(props: Parameters<typeof OnboardingMapping>[0]): string {
  return renderToStaticMarkup(<OnboardingMapping {...props} />);
}

describe("onboarding mapping view (K02)", () => {
  it("positive: a complete mapping is ready and lists only the available target", () => {
    const html = render({
      targets: [uat],
      accounts,
      stacks: [{ target_key: "uat-network", source_dir: "stacks/network", state_key_ref: "uat-state" }],
    });
    expect(html).toContain("Mapping is ready: 1 target(s), 1 stack(s).");
    expect(html).toContain('<option value="uat-network"');
    expect(html).toContain("uat-state");
    expect(html).not.toContain("Mapping problems");
  });

  it("negative: a target with no available environment pair is shown as missing and cannot be selected", () => {
    const html = render({ targets: [uat, prod], accounts, stacks: [] });
    expect(html).toContain("1 problem(s) to fix before this mapping can be used.");
    expect(html).toContain("Missing: no available account for this environment");
    expect(html).not.toContain('<option value="prod-network"');
    expect(html).toContain('role="alert"');
  });

  it("negative: a dependency cycle and a duplicate state key are listed as visible alerts", () => {
    const html = render({
      targets: [uat],
      accounts,
      stacks: [
        { target_key: "uat-network", source_dir: "stacks/a", state_key_ref: "same", depends_on: "uat-network:stacks/b" },
        { target_key: "uat-network", source_dir: "stacks/b", state_key_ref: "same", depends_on: "uat-network:stacks/a" },
      ],
    });
    expect(html).toContain("The stack dependencies form a cycle. Remove one dependency.");
    expect(html).toContain("Two stacks use this state key reference.");
    expect(html).toContain("3 problem(s) to fix");
  });

  it("empty: with no account reference the choice is withheld and a note explains why", () => {
    const html = render({ targets: [uat], accounts: [], stacks: [] });
    expect(html).toContain("No target can be selected yet.");
    expect(html).not.toContain('id="om-target"');
  });

  it("labels the target choice for keyboard and screen reader users", () => {
    const html = render({ targets: [uat], accounts, stacks: [] });
    expect(html).toContain('<label for="om-target"');
    expect(html).toContain("<caption>Targets and their AWS pair</caption>");
  });
});
