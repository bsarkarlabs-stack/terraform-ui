// Resolves the selected project for a server page (C2-1, C2-2). Server-only.
// Only projects the caller is a member of are listed by the API, so an unknown slug and a project the caller
// cannot see give the same answer (the not-found state), exactly like the API.
import { listProjects } from "./api/projects";
import type { ApiResult } from "./api/client";
import type { ProjectOut } from "./api/types";

export type ProjectResolution =
  | { kind: "ok"; project: ProjectOut; projects: ProjectOut[] }
  | { kind: "none"; projects: ProjectOut[] } // the caller has no projects yet
  | { kind: "unknown"; id: string; projects: ProjectOut[] }
  | { kind: "unavailable" };

export async function resolveProject(raw: string | undefined): Promise<ProjectResolution> {
  const listed: ApiResult<ProjectOut[]> = await listProjects();
  if (!listed.ok) return { kind: "unavailable" };
  const projects = listed.data;
  if (projects.length === 0) return { kind: "none", projects };
  if (raw === undefined || raw === "") return { kind: "ok", project: projects[0], projects };
  const found = projects.find((p) => p.slug === raw);
  return found ? { kind: "ok", project: found, projects } : { kind: "unknown", id: raw, projects };
}

export function projectQuery(slug: string): string {
  return `project=${encodeURIComponent(slug)}`;
}
