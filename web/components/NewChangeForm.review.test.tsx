import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactNode } from "react";
import { ReviewSummary } from "./ReviewSummary";
import { NewChangeForm } from "./NewChangeForm";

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

// A02 review screen (EC2 form). Static markup only: the click that opens the review, focus moves and the send need a
// browser run (Ritu, T-A02).
const rows = [
  { key: "target", label: "Target", value: "Unified UAT (uat)" },
  { key: "field:ami", label: "ami", value: "ami-0123" },
  { key: "summary", label: "Summary", value: "Web tier" },
  { key: "field:count", label: "count", value: "Not set" },
];

describe("ReviewSummary (A02 review step)", () => {
  it("shows every reviewed value under its label, with submit and back actions", () => {
    const html = renderToStaticMarkup(<ReviewSummary rows={rows} pending={false} onSubmit={() => {}} onBack={() => {}} />);
    expect(html).toContain("Review the request");
    expect(html).toContain("<strong>ami</strong></dt><dd>ami-0123</dd>");
    expect(html).toContain("<dd>Not set</dd>");
    expect(html).toContain("Submit request");
    expect(html).toContain("Back to the form");
    expect(html).not.toContain("aria-busy");
  });

  it("keeps rows that share a label, and disables the actions while sending", () => {
    const duplicate = [
      { key: "field:name", label: "name", value: "first" },
      { key: "field:name-2", label: "name", value: "second" },
    ];
    const html = renderToStaticMarkup(<ReviewSummary rows={duplicate} pending onSubmit={() => {}} onBack={() => {}} />);
    expect(html).toContain("<dd>first</dd>");
    expect(html).toContain("<dd>second</dd>");
    expect(html).toContain("Sending…");
    expect(html).toContain('aria-busy="true"');
    expect(html).toContain("disabled");
  });
});

describe("NewChangeForm before any review (A02)", () => {
  const form = {
    resource_type: "aws_instance",
    provider_version: "5",
    fields: [{ name: "ami", kind: "string", required: true, description: "" }],
  };
  const html = renderToStaticMarkup(
    <NewChangeForm
      slug="p"
      targetKey="uat"
      targetLabel="Unified UAT (uat)"
      form={form as never}
      selectors={{}}
      modifyChoices={[]}
      initialOperation="create"
      initialItemId={null}
    />,
  );

  it("asks for the required summary and fields, and offers only the review button", () => {
    expect(html).toContain("Summary (required)");
    expect(html).toContain('id="field-ami"');
    expect(html).toContain("Review request");
    expect(html).not.toContain('type="submit" disabled');
  });

  it("does not show the review, or send anything, until the form is reviewed", () => {
    expect(html).not.toContain("Review the request");
    expect(html).not.toContain("Submit request");
    expect(html).not.toContain('role="alert"');
  });
});
