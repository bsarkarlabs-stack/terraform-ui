// Layout data that comes from the API (C2-1, C8). Each piece loads inside its own Suspense boundary, so the root
// layout itself does not wait for the API, and the not-found and static pages can still be prerendered.
import { ProjectSwitcher } from "@/components/ProjectSwitcher";
import { listProjects } from "@/lib/api/projects";

export async function ApiBanner() {
  const listed = await listProjects();
  return (
    <div className="mock-banner" role="note">
      {listed.ok
        ? "Connected to the platform API. Pages marked Pending show integrations that are not built yet."
        : "The platform API is not reachable. Data pages show an error until it is back."}
    </div>
  );
}

export async function ProjectSwitcherLoader() {
  const listed = await listProjects();
  return <ProjectSwitcher projects={listed.ok ? listed.data : []} />;
}
