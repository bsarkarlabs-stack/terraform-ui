import Link from "next/link";

// Sub-pages of one request. Links keep the request id, so the three views stay in step.
export function RequestSubnav({ requestId, current }: { requestId: string; current: "overview" | "diff" | "plan" }) {
  const items: { key: "overview" | "diff" | "plan"; label: string; href: string }[] = [
    { key: "overview", label: "Overview", href: `/requests/${requestId}` },
    { key: "diff", label: "Code diff", href: `/requests/${requestId}/diff` },
    { key: "plan", label: "Plan review", href: `/requests/${requestId}/plan` },
  ];
  return (
    <nav className="subnav" aria-label="Request sections">
      {items.map((item) => (
        <Link key={item.key} href={item.href} aria-current={item.key === current ? "page" : undefined}>
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
