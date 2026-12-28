import Link from "next/link";

// Sub-pages of one request. Links keep the request code and the project, so the views stay in step.
export function RequestSubnav({
  requestId,
  projectSlug,
  current,
}: {
  requestId: string;
  projectSlug: string;
  current: "overview" | "diff" | "plan";
}) {
  const query = `?project=${encodeURIComponent(projectSlug)}`;
  const base = `/requests/${encodeURIComponent(requestId)}`;
  const items: { key: "overview" | "diff" | "plan"; label: string; href: string }[] = [
    { key: "overview", label: "Overview", href: `${base}${query}` },
    { key: "diff", label: "Code diff", href: `${base}/diff${query}` },
    { key: "plan", label: "Plan review", href: `${base}/plan${query}` },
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
