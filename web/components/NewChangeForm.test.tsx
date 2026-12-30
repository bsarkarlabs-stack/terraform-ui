import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactNode } from "react";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/app/requests/new/actions", () => ({ submitChange: vi.fn() }));
vi.mock("@/components/OperationChoice", () => ({ OperationChoice: () => null }));
vi.mock("@/components/idempotency-key", () => ({ newIdempotencyKey: () => "k" }));
vi.mock("@/lib/inventory-view", async () => await import("../lib/inventory-view"));
vi.mock("@/lib/selector-fields", async () => await import("../lib/selector-fields"));
vi.mock("@/lib/change-payload", async () => await import("../lib/change-payload"));

import { NewChangeForm } from "./NewChangeForm";

const form = {
  resource_type: "aws_subnet",
  provider_version: "5",
  fields: [{ name: "vpc_id", kind: "string", required: true, description: "" }],
};
const render = (props: { dedicatedHref?: string }) =>
  renderToStaticMarkup(
    <NewChangeForm
      slug="p"
      targetKey="uat"
      targetLabel="UAT"
      form={form as never}
      selectors={{ vpc: [] }}
      modifyChoices={[]}
      initialOperation="create"
      initialItemId={null}
      {...props}
    />,
  );

describe("NewChangeForm (F1)", () => {
  it("sends a create with its own form to that form, with no submit button here", () => {
    const html = render({ dedicatedHref: "/catalog/subnet?project=p&target=uat" });
    expect(html).toContain('href="/catalog/subnet?project=p&amp;target=uat"');
    expect(html).not.toContain('type="submit"');
    expect(html).not.toContain("field-vpc_id");
  });

  it("says where to get values when a selector is empty", () => {
    const html = render({});
    expect(html).toContain('href="/inventory?project=p&amp;target=uat"');
    expect(html).toContain('type="submit"');
  });
});

describe("NewChangeForm modify (C02)", () => {
  const modify = (resourceType: string, fields: unknown[]) =>
    renderToStaticMarkup(
      <NewChangeForm
        slug="p"
        targetKey="uat"
        targetLabel="UAT"
        form={{ resource_type: resourceType, provider_version: "5", fields } as never}
        selectors={{
          vpc: [{ id: "v", value: "vpc-mock-01", label: "mock-vpc (10.10.0.0/16)" }],
          security_group: [{ id: "1", value: "sg-mock-01", label: "shared", ownership_status: "managed" }] as never,
        }}
        modifyChoices={[{ id: "i", label: "web", deployed: true, reference: `${resourceType}.web` }]}
        initialOperation="modify"
        initialItemId="i"
      />,
    );

  it("shows the rule fields of a security group, with fixed choices and the inventory's groups", () => {
    const html = modify("aws_security_group", [{ name: "name", kind: "text", required: false, description: "" }]);
    expect(html).toContain('<select id="field-direction"');
    expect(html).toContain('<option value="ingress">ingress</option>');
    expect(html).toContain('<select id="field-source_group_id"');
    expect(html).toContain('<option value="sg-mock-01">');
    expect(html).toContain('id="field-from_port"');
    expect(html).not.toContain('id="field-name"');
  });

  it("shows ownership only for an option that has one", () => {
    const html = modify("aws_security_group", []);
    expect(html).toContain('<option value="vpc-mock-01">mock-vpc (10.10.0.0/16)</option>');
    expect(html).toMatch(/<option value="sg-mock-01">shared \([^)]+\)<\/option>/);
  });

  it("does not require a subnet's VPC", () => {
    const html = modify("aws_subnet", form.fields);
    expect(html).toContain("field-vpc_id");
    expect(html).not.toContain("vpc_id (required)");
  });
});
