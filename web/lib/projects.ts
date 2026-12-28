// Project scoping for mock data. Pages read ?project=<id>. An unknown or missing id falls back to the default
// project only when the parameter is missing. An unknown id is reported as unknown, never silently replaced.
import {
  DEFAULT_PROJECT_ID,
  auditEvents,
  inventory,
  projects,
  requests,
  runs,
  secretRefs,
  targets,
  type MockProject,
  type MockRequest,
  type MockRun,
  type Target,
} from "./mock-data";

export type ProjectLookup = { project: MockProject } | { unknownId: string };

export function lookupProject(id: string | undefined): ProjectLookup {
  const wanted = id === undefined || id === "" ? DEFAULT_PROJECT_ID : id;
  const found = projects.find((p) => p.id === wanted);
  return found ? { project: found } : { unknownId: wanted };
}

export function projectTargets(projectId: string): Target[] {
  return targets.filter((t) => t.projectId === projectId);
}

export function projectRequests(projectId: string): MockRequest[] {
  return requests.filter((r) => r.projectId === projectId);
}

export function requestById(id: string): MockRequest | undefined {
  return requests.find((r) => r.id === id);
}

export function projectRuns(projectId: string): MockRun[] {
  const ids = new Set(projectRequests(projectId).map((r) => r.id));
  return runs.filter((run) => ids.has(run.requestId));
}

export function projectInventory(projectId: string) {
  const ids = new Set(projectTargets(projectId).map((t) => t.id));
  return inventory.filter((item) => ids.has(item.targetId));
}

export function projectSecrets(projectId: string) {
  return secretRefs.filter((s) => s.projectId === projectId);
}

export function projectAudit(projectId: string) {
  return auditEvents.filter((e) => e.projectId === projectId);
}

export const TERMINAL_STATES: readonly string[] = ["Completed", "Failed", "Rejected"];

export function isOpen(request: MockRequest): boolean {
  return !TERMINAL_STATES.includes(request.state);
}

export function filterRequests(list: MockRequest[], state: string | undefined): MockRequest[] {
  if (!state || state === "all") return list;
  if (state === "open") return list.filter(isOpen);
  return list.filter((r) => r.state === state);
}

// The selected project: the id in /projects/<id>/... wins, then ?project=, then the default.
export function selectedProjectId(pathname: string, queryValue: string | null): string {
  if (pathname.startsWith("/projects/")) {
    const fromPath = pathname.split("/")[2];
    if (fromPath) return fromPath;
  }
  return queryValue ?? DEFAULT_PROJECT_ID;
}

export function targetLabel(targetId: string): string {
  return targets.find((t) => t.id === targetId)?.label ?? targetId;
}

export function projectHref(path: string, projectId: string): string {
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}project=${encodeURIComponent(projectId)}`;
}
