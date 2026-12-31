import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { LinkSourceForm } from "./LinkSourceForm";

vi.mock("@/app/accounts/actions", () => ({
  linkRepositorySourceAction: vi.fn(async () => ({ ok: true })),
}));

describe("LinkSourceForm", () => {
  it("offers Not linked and the listed names, and selects the current link", () => {
    const html = renderToStaticMarkup(
      <LinkSourceForm slug="proj-demo" label="demo" current="demo-repo" names={["demo-repo", "infra"]} />,
    );
    expect(html).toContain("Not linked");
    expect(html).toContain('value="demo-repo"');
    expect(html).toContain('value="infra"');
    expect(html).toContain("Save link");
  });

  it("shows no path, only names", () => {
    const html = renderToStaticMarkup(
      <LinkSourceForm slug="proj-demo" label="demo" current={null} names={["demo-repo"]} />,
    );
    expect(html).not.toMatch(/\/[a-z]+\/[a-z]+/i);
    expect(html).not.toContain("/home");
  });
});
