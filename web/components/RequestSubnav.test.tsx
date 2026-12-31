import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { RequestSubnav } from "./RequestSubnav";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode; "aria-current"?: "page" }) => (
    <a href={href} aria-current={rest["aria-current"]}>
      {children}
    </a>
  ),
}));

describe("RequestSubnav Plan review tab (plan_and_approval, D-035)", () => {
  it("hides the Plan review tab while the flag is off", () => {
    const html = renderToStaticMarkup(
      <RequestSubnav requestId="req-0303" projectSlug="alpha" current="overview" planEnabled={false} />,
    );
    expect(html).toContain("Overview");
    expect(html).toContain("Code diff");
    expect(html).not.toContain("Plan review");
    expect(html).not.toContain("/plan?project=");
  });

  it("shows the Plan review tab with its link while the flag is on", () => {
    const html = renderToStaticMarkup(
      <RequestSubnav requestId="req-0303" projectSlug="alpha" current="plan" planEnabled={true} />,
    );
    expect(html).toContain("Plan review");
    expect(html).toContain('href="/requests/req-0303/plan?project=alpha"');
    expect(html).toContain('aria-current="page"');
  });
});
