import Link from "next/link";

// Sub-pages of one request. Links keep the request code and the project, so the views stay in step.
// The Plan review tab shows only when the plan_and_approval flag is on (D-035). The caller reads the flag.
export function RequestSubnav({
  requestId,
  projectSlug,
  current,
  planEnabled,
}: {
  requestId: string;
  projectSlug: string;
  current: "overview" | "diff" | "plan";
  planEnabled: boolean;
}) {
  const query = `?project=${encodeURIComponent(projectSlug)}`;
  const base = `/requests/${encodeURIComponent(requestId)}`;
  const items: { key: "overview" | "diff" | "plan"; label: string; href: string }[] = [
    { key: "overview", label: "Overview", href: `${base}${query}` },
    { key: "diff", label: "Code diff", href: `${base}/diff${query}` },
    ...(planEnabled ? [{ key: "plan" as const, label: "Plan review", href: `${base}/plan${query}` }] : []),
  ];
  return (
    <nav className="subnav" aria-label="Request sections">
      {items.map((item) => (
        <Link key={item.key} href={item.href} prefetch={false} aria-current={item.key === current ? "page" : undefined}>
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
