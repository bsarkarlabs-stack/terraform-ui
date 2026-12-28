// Path helpers for the navigation (C2-1). No data here: pages read the platform API through lib/api.
// The selected project is the slug in /projects/<slug>/..., else ?project=<slug>, else none (the server then
// uses the first project the caller belongs to, the same rule as the project switcher).

export function selectedProjectId(pathname: string, queryValue: string | null): string | null {
  if (pathname.startsWith("/projects/")) {
    const fromPath = pathname.split("/")[2];
    if (fromPath && fromPath !== "new") return fromPath;
  }
  return queryValue && queryValue !== "" ? queryValue : null;
}

export function projectHref(path: string, projectId: string | null): string {
  if (!projectId) return path;
  const separator = path.includes("?") ? "&" : "?";
  return `${path}${separator}project=${encodeURIComponent(projectId)}`;
}
