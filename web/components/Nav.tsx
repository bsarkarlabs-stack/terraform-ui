"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const items = [
  { href: "/", label: "Dashboard" },
  { href: "/catalog", label: "Resource catalog" },
  { href: "/requests", label: "Change requests" },
  { href: "/settings", label: "Project settings" },
];

export function Nav() {
  const pathname = usePathname();
  return (
    <nav className="nav">
      {items.map((item) => {
        const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
        return (
          <Link key={item.href} href={item.href} aria-current={active ? "page" : undefined}>
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
