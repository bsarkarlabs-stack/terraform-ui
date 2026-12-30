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
