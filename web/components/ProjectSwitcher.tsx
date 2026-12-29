"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { ProjectOut } from "@/lib/api/types";
import { selectedProjectId, selectedProjectName } from "@/lib/projects";

// Changes the selected project (C2-1). Projects come from the API (only the caller's memberships).
// On /projects/<slug>/... the slug is part of the path and is replaced there. Everywhere else it goes into ?project=.
// On /projects/new no project is selected, so the switcher shows a placeholder instead of the first project.
export function ProjectSwitcher({ projects }: { projects: ProjectOut[] }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const onNewProject = pathname === "/projects/new";
  const selected = onNewProject ? "" : (selectedProjectId(pathname, searchParams.get("project")) ?? projects[0]?.slug ?? "");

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
      {/* The sidebar is narrow, so a long name is cut off. The title shows the full name on hover (T-C13 DEF-12). */}
      <select
        id="project-select"
        value={selected}
        title={selectedProjectName(projects, selected)}
        onChange={(event) => choose(event.target.value)}
      >
        {selected === "" && (
          <option value="" disabled>
            Choose a project
          </option>
        )}
        {projects.map((p) => (
          <option key={p.slug} value={p.slug}>
            {p.name}
          </option>
        ))}
      </select>
    </div>
  );
}
