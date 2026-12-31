import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { RequestPlanLink } from "./request-plan-link";

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

describe("RequestPlanLink (G04 link)", () => {
  it("links to the plan review of the request in the project", () => {
    const html = renderToStaticMarkup(<RequestPlanLink requestCode="req-0303" projectSlug="alpha" />);
    expect(html).toContain('href="/requests/req-0303/plan?project=alpha"');
    expect(html).toContain("Open the plan review");
  });

  it("encodes the code and the project so they cannot change the path", () => {
    const html = renderToStaticMarkup(<RequestPlanLink requestCode="a/../b" projectSlug="x y" />);
    expect(html).toContain('href="/requests/a%2F..%2Fb/plan?project=x%20y"');
  });
});
