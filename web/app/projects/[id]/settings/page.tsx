import { notFound } from "next/navigation";
import { ProjectSettingsForm } from "@/components/ProjectSettingsForm";
import { EmptyState, PageHeader, TableWrap } from "@/components/ui";
import { environmentPolicies, integrationCatalog, projects } from "@/lib/mock-data";
import { projectTargets } from "@/lib/projects";

export function generateStaticParams() {
  return projects.map((p) => ({ id: p.id }));
}

export default async function ProjectSettingsPage({ params }: PageProps<"/projects/[id]/settings">) {
  const { id } = await params;
  const project = projects.find((p) => p.id === id);
  if (!project) notFound();

  const targets = projectTargets(project.id);
  const environments = environmentPolicies.filter((policy) =>
    targets.some((t) => t.environment === policy.environment),
  );

  return (
    <>
      <PageHeader
        title="Project settings"
        mock
        subtitle={`Settings for ${project.name}. Changes here are not saved to the platform yet.`}
      />

      <h2>General</h2>
      <div className="panel">
        <ProjectSettingsForm key={project.id} project={project} />
      </div>

      <h2>Environment mapping</h2>
      {environments.length === 0 ? (
        <EmptyState title="No environments mapped">Add a target first, then its environment appears here.</EmptyState>
      ) : (
        <TableWrap caption="Environment rules">
          <table>
            <thead>
              <tr>
                <th>Environment</th>
                <th>Apply rule</th>
                <th>Approval rule</th>
                <th>State key pattern</th>
              </tr>
            </thead>
            <tbody>
              {environments.map((e) => (
                <tr key={e.environment}>
                  <td>{e.label}</td>
                  <td>{e.applyRule}</td>
                  <td>{e.approvalRule}</td>
                  <td>
                    <code>{e.stateKeyPattern}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Connections</h2>
      <TableWrap caption="Connection status">
        <table>
          <thead>
            <tr>
              <th>Connection</th>
              <th>Status</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody>
            {integrationCatalog.map((c) => (
              <tr key={c.id}>
                <td>{c.name}</td>
                <td>{c.status}</td>
                <td>{c.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
    </>
  );
}
