import Link from "next/link";
import { notFound } from "next/navigation";
import { ForbiddenState } from "@/components/ApiStates";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { getProject } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";
import {
  activationStatusText,
  changeSummary,
  getActivationPreview,
  routeSummary,
} from "@/lib/project-activation";
import { ActivationForm } from "./ActivationForm";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// The routing preview and activation (K04). Off by default: with the flag off the page is a real 404 and no link is
// shown. Only project admins see the routing or the activation form, and the API checks the same role on every call.
export default async function ProjectActivationPage({ params }: { params: Params }) {
  if (!(await featureEnabled("project_activation"))) notFound();
  const { id } = await params;
  const project = await getProject(id);
  if (!project.ok) {
    if (project.kind === "not_found" || project.kind === "forbidden") {
      return <ErrorState title="Project not found">There is no project you can open with this name.</ErrorState>;
    }
    return <ErrorState title="This project could not be loaded. Try again in a moment." />;
  }
  if (project.data.role !== "admin") return <ForbiddenState what="activate the targets of this project" />;
  const slug = project.data.slug;
  const preview = await getActivationPreview(slug);
  if (!preview.ok) return <ErrorState title="The routing preview could not be loaded. Try again in a moment." />;
  const routing = preview.data;
  const encoded = encodeURIComponent(slug);

  return (
    <>
      <p>
        <Link href={`/projects/${encoded}?project=${encoded}`}>Back to the project</Link>
      </p>
      <PageHeader
        title="Project activation"
        subtitle={`Routing preview for ${project.data.name}. Review it before you activate any target.`}
      />
      <p role="status">{activationStatusText(routing)}</p>

      <h2>Routing preview</h2>
      {routing.routes.length === 0 ? (
        <EmptyState title="No target yet">Add a target and a stack in project settings first.</EmptyState>
      ) : (
        <TableWrap caption="Targets and stacks, with the route each one would use">
          <table>
            <thead>
              <tr>
                <th scope="col">Target</th>
                <th scope="col">Environment</th>
                <th scope="col">Stack</th>
                <th scope="col">Route</th>
              </tr>
            </thead>
            <tbody>
              {routing.routes.map((route) => (
                <tr key={`${route.target_key}:${route.stack_source_dir ?? "none"}`}>
                  <td>{route.target_key}</td>
                  <td>{route.environment}</td>
                  <td>{routeSummary(route)}</td>
                  <td>{route.status === "routable" ? "Routable" : `Blocked: ${route.reason ?? "not routable"}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Open changes and where they would route</h2>
      {routing.changes.length === 0 ? (
        <p className="hint">No open change in this project.</p>
      ) : (
        <TableWrap caption="Open changes with their target and stack">
          <table>
            <thead>
              <tr>
                <th scope="col">Change</th>
                <th scope="col">State</th>
                <th scope="col">Target</th>
                <th scope="col">Stack</th>
                <th scope="col">Route</th>
              </tr>
            </thead>
            <tbody>
              {routing.changes.map((change) => (
                <tr key={change.code}>
                  <td>{change.code}</td>
                  <td>{change.state}</td>
                  <td>{change.target_key}</td>
                  <td>{changeSummary(change)}</td>
                  <td>{change.status === "routable" ? "Routable" : `Blocked: ${change.reason ?? "not routable"}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      {routing.changes_total > routing.changes.length && (
        <p className="hint">Showing {routing.changes.length} of {routing.changes_total} open changes.</p>
      )}

      <ActivationForm
        slug={slug}
        digest={routing.digest}
        eligible={routing.eligible_target_keys}
        initiallyActive={routing.active_target_keys}
      />
    </>
  );
}
