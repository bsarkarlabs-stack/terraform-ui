import Link from "next/link";
import { notFound } from "next/navigation";
import { AgentStatusTable } from "@/components/agent-status-table";
import { BACKGROUND_NOT_CONFIGURED_LABEL } from "@/lib/agent-execution-status";
import { DefinitionList, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listAgents } from "@/lib/api/audit-and-connections";
import { getProject, listTargets } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// The project id in the path is its slug (C2-1). A project you cannot see is the same as one that does not exist.
export default async function ProjectOverviewPage({ params }: { params: Params }) {
  const { id } = await params;
  const project = await getProject(id);
  if (!project.ok) {
    if (project.kind === "not_found" || project.kind === "forbidden") notFound();
    return <ErrorState title="This project could not be loaded. Try again in a moment." />;
  }
  const [targets, agents] = await Promise.all([listTargets(id), listAgents(project.data.slug)]);
  const slug = encodeURIComponent(project.data.slug);
  // Optional pages (D-035): a link appears only when its flag is on. Each page checks the flag and the role itself.
  const [ec2Pilot, activation] = await Promise.all([featureEnabled("ec2_pilot"), featureEnabled("project_activation")]);

  return (
    <>
      <PageHeader
        title={project.data.name}
        subtitle={project.data.description || "No description."}
        actions={
          <>
            <Link className="btn primary" href={`/requests/new?project=${slug}`}>
              New change
            </Link>
            <Link className="btn secondary" href={`/projects/${slug}/settings`}>
              Project settings
            </Link>
            {activation && project.data.role === "admin" && (
              <Link className="btn secondary" href={`/projects/${slug}/activation`}>
                Activation
              </Link>
            )}
            {ec2Pilot && (
              <Link className="btn secondary" href={`/projects/${slug}/ec2-pilot`}>
                EC2 pilot
              </Link>
            )}
          </>
        }
      />

      <DefinitionList
        items={[
          ["Project id", project.data.slug],
          ["Your role", project.data.role],
          ["Policy label", project.data.policy_label],
        ]}
      />

      <h2>Targets and environments</h2>
      {!targets.ok ? (
        <ErrorState title="Targets could not be loaded. Try again in a moment." />
      ) : targets.data.length === 0 ? (
        <EmptyState title="No targets yet" action={{ href: `/accounts?project=${slug}`, label: "Open AWS accounts" }}>
          A target is added once an AWS account is connected by reference.
        </EmptyState>
      ) : (
        <TableWrap caption="Targets for this project">
          <table>
            <thead>
              <tr>
                <th>Target</th>
                <th>Environment</th>
                <th>Region</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {targets.data.map((t) => (
                <tr key={t.key}>
                  <td>{t.label}</td>
                  <td>{t.environment}</td>
                  <td>{t.region_label}</td>
                  <td>{t.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Cursor agents</h2>
      {!agents.ok ? (
        <ErrorState title="Agent status could not be loaded. Try again in a moment." />
      ) : agents.data.total === 0 ? (
        <EmptyState title="No agent has registered yet">
          Manual Cursor IDE work registers an agent when it first calls the platform.
        </EmptyState>
      ) : (
        <>
          <AgentStatusTable caption="Cursor agents for this project" projectSlug={project.data.slug} agents={agents.data.items} />
          {agents.data.total > agents.data.items.length && (
            <p className="hint">
              Showing {agents.data.items.length} of {agents.data.total} agents. <Link href={`/integrations?project=${slug}`}>See all agents on Integrations</Link>.
            </p>
          )}
        </>
      )}
      <p className="hint">Background execution: {BACKGROUND_NOT_CONFIGURED_LABEL}. Background agents are a later stage.</p>
    </>
  );
}
