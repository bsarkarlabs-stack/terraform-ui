"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useState } from "react";
import { projectHref, selectedProjectId } from "@/lib/projects";

type Item = {
  label: string;
  // Paths that carry the selected project in ?project=. Project-id paths are built from the selection.
  href: (projectId: string | null) => string;
  scoped: boolean;
  active: (pathname: string) => boolean;
};

const exact = (path: string) => (pathname: string) => pathname === path;
const prefix = (path: string) => (pathname: string) => pathname === path || pathname.startsWith(`${path}/`);

const sections: { title: string; items: Item[] }[] = [
  {
    title: "Overview",
    items: [
      { label: "Dashboard", href: () => "/", scoped: true, active: exact("/") },
      { label: "Projects", href: () => "/projects", scoped: false, active: exact("/projects") },
    ],
  },
  {
    title: "Infrastructure",
    items: [
      { label: "AWS accounts", href: () => "/accounts", scoped: true, active: exact("/accounts") },
      { label: "Environments", href: () => "/environments", scoped: true, active: exact("/environments") },
      { label: "Inventory", href: () => "/inventory", scoped: true, active: exact("/inventory") },
      { label: "Resource catalog", href: () => "/catalog", scoped: false, active: prefix("/catalog") },
    ],
  },
  {
    title: "Changes",
    items: [
      { label: "New change", href: () => "/requests/new", scoped: true, active: exact("/requests/new") },
      {
        label: "Change requests",
        href: () => "/requests",
        scoped: true,
        active: (p) => p.startsWith("/requests") && p !== "/requests/new",
      },
      { label: "Agents", href: () => "/agents", scoped: true, active: exact("/agents") },
      { label: "Deployments", href: () => "/deployments", scoped: true, active: exact("/deployments") },
    ],
  },
  {
    title: "Admin",
    items: [
      {
        label: "Project settings",
        href: (id) => (id ? `/projects/${encodeURIComponent(id)}/settings` : "/projects"),
        scoped: false,
        active: (p) => p.endsWith("/settings") && p.startsWith("/projects/"),
      },
      { label: "Owner settings", href: () => "/settings", scoped: false, active: exact("/settings") },
      { label: "Integrations", href: () => "/integrations", scoped: true, active: exact("/integrations") },
      { label: "Secrets", href: () => "/secrets", scoped: true, active: exact("/secrets") },
      { label: "Users and roles", href: () => "/users", scoped: true, active: exact("/users") },
      { label: "Audit log", href: () => "/audit", scoped: true, active: exact("/audit") },
    ],
  },
];

export function Nav() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const projectId = selectedProjectId(pathname, searchParams.get("project"));

  // On phones the full list fills the first screen, so it opens from a Menu button (T-C13 DEF-06). Desktop always shows it.
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        className="nav-toggle"
        aria-expanded={open}
        aria-controls="main-nav"
        onClick={() => setOpen((value) => !value)}
      >
        Menu
      </button>
      <nav id="main-nav" className={open ? "nav is-open" : "nav"} aria-label="Main" onClick={() => setOpen(false)}>
        {sections.map((section) => (
          <div key={section.title} className="nav-section">
            <div className="nav-title">{section.title}</div>
            {section.items.map((item) => {
              const base = item.href(projectId);
              const href = item.scoped ? projectHref(base, projectId) : base;
              const active = item.active(pathname);
              return (
                <Link key={item.label} href={href} aria-current={active ? "page" : undefined}>
                  {item.label}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>
    </>
  );
}
