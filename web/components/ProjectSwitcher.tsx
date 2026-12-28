"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { projects } from "@/lib/mock-data";
import { selectedProjectId } from "@/lib/projects";

// Changes the selected project. On /projects/<id>/... the id is part of the path, so it is replaced there.
// Everywhere else the choice goes into ?project=<id>.
export function ProjectSwitcher() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const current = selectedProjectId(pathname, searchParams.get("project"));

  function choose(id: string) {
    if (pathname.startsWith("/projects/") && pathname.split("/").length >= 3) {
      router.push(pathname.replace(/^\/projects\/[^/]+/, `/projects/${id}`));
      return;
    }
    const params = new URLSearchParams(searchParams.toString());
    params.set("project", id);
    router.push(`${pathname}?${params.toString()}`);
  }

  return (
    <div className="project-switcher">
      <label htmlFor="project-select">Project</label>
      <select id="project-select" value={current} onChange={(event) => choose(event.target.value)}>
        {projects.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
    </div>
  );
}
