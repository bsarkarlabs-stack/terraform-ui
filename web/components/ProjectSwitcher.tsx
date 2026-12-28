"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { ProjectOut } from "@/lib/api/types";

// Changes the selected project (C2-1). Projects come from the API (only the caller's memberships).
// On /projects/<slug>/... the slug is part of the path and is replaced there. Everywhere else it goes into ?project=.
export function ProjectSwitcher({ projects }: { projects: ProjectOut[] }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const fromPath = pathname.startsWith("/projects/") ? pathname.split("/")[2] : undefined;
  const selected = fromPath ?? searchParams.get("project") ?? projects[0]?.slug ?? "";

  function choose(slug: string) {
    if (pathname.startsWith("/projects/") && pathname.split("/").length >= 3) {
      router.push(pathname.replace(/^\/projects\/[^/]+/, `/projects/${encodeURIComponent(slug)}`));
      return;
    }
    const params = new URLSearchParams(searchParams.toString());
    params.set("project", slug);
    router.push(`${pathname}?${params.toString()}`);
  }

  if (projects.length === 0) {
    return (
      <div className="project-switcher">
        <span className="hint">No projects you can open.</span>
      </div>
    );
  }

  return (
    <div className="project-switcher">
      <label htmlFor="project-select">Project</label>
      <select id="project-select" value={selected} onChange={(event) => choose(event.target.value)}>
        {projects.map((p) => (
          <option key={p.slug} value={p.slug}>
            {p.name}
          </option>
        ))}
      </select>
    </div>
  );
}
