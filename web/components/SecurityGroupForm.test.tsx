import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { SecurityGroupForm, type VpcWithGroups } from "./SecurityGroupForm";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/app/catalog/security-group/actions", () => ({
  checkSecurityGroupAction: vi.fn(),
  submitSecurityGroupAction: vi.fn(),
}));

// A02 (T-A02, T-D03): the security-group form renders its VPC choice from the target's VPCs and sends the review first.
// Refused values and focus after a failed check need a browser run (Ritu), because they happen after a click.
const target = { key: "uat", label: "Unified UAT (uat)" } as never;
const vpc: VpcWithGroups = { id: "vpc-mock-01", name: "mock-main-vpc", cidr: "10.10.0.0/16", groups: [] } as never;

const render = (vpcs: VpcWithGroups[]) => renderToStaticMarkup(<SecurityGroupForm slug="p" target={target} vpcs={vpcs} />);

describe("SecurityGroupForm rendering (T-A02, T-D03)", () => {
  it("offers the target's VPC and the review button, with no error shown before a check", () => {
    const html = render([vpc]);
    expect(html).toContain('aria-label="Security group request"');
    expect(html).toContain('<option value="vpc-mock-01"');
    expect(html).toContain("Review request");
    expect(html).not.toContain("aria-invalid");
    expect(html).not.toContain("No VPC is known for this target");
  });

  it("refuses to render a form when the target has no VPC", () => {
    const html = render([]);
    expect(html).toContain("No VPC is known for this target, so a security group cannot be requested here.");
    expect(html).not.toContain('aria-label="Security group request"');
  });
});
