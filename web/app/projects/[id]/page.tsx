import Link from "next/link";
import { notFound } from "next/navigation";
import { EmptyState, DefinitionList, PageHeader, TableWrap } from "@/components/ui";
import { integrationCatalog, projects, users } from "@/lib/mock-data";
import { projectTargets } from "@/lib/projects";

// Known project ids are fixed at build time (mock). The proxy also returns a real 404 for unknown ids.
export function generateStaticParams() {
  return projects.map((p) => ({ id: p.id }));
}

export default async function ProjectOverviewPage({ params }: PageProps<"/projects/[id]">) {
  const { id } = await params;
  const project = projects.find((p) => p.id === id);
  if (!project) notFound();

  const targets = projectTargets(project.id);
  const members = users.filter((u) => u.roles[project.id]?.length);

  return (
    <>
      <PageHeader
        title={project.name}
        subtitle={project.description}
        mock
        actions={
          <>
            <Link className="btn primary" href={`/requests/new?project=${project.id}`}>
              New change
            </Link>
            <Link className="btn secondary" href={`/projects/${project.id}/settings`}>
              Project settings
            </Link>
          </>
        }
      />

      <DefinitionList
        items={[
          ["Project id", project.id],
          ["Status", project.status === "onboarding" ? "Onboarding (empty)" : "Active"],
          ["Source repository", project.sourceRepo],
          ["Automation repository", project.automationRepo],
          ["AWS accounts and environments", `${targets.length} target(s), mock`],
          ["Integrations connected", `0 of ${integrationCatalog.length}`],
        ]}
      />

      <h2>Accounts and environments</h2>
      {targets.length === 0 ? (
        <EmptyState title="No AWS accounts yet" action={{ href: "/accounts", label: "Open AWS accounts" }}>
          Accounts are added in the project registry (phase B). Nothing is connected here.
        </EmptyState>
      ) : (
        <TableWrap caption="Accounts and environments for this project">
          <table>
            <thead>
              <tr>
                <th>Target</th>
                <th>Environment</th>
                <th>Account (placeholder)</th>
              </tr>
            </thead>
            <tbody>
              {targets.map((t) => (
                <tr key={t.id}>
                  <td>{t.label}</td>
                  <td>{t.environment}</td>
                  <td>{t.accountLabel}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Members (planned roles, not enforced yet)</h2>
      {members.length === 0 ? (
        <EmptyState title="No members yet">Users and roles are planned in phase B (D2).</EmptyState>
      ) : (
        <TableWrap caption="Members of this project">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Roles</th>
              </tr>
            </thead>
            <tbody>
              {members.map((u) => (
                <tr key={u.id}>
                  <td>{u.displayName}</td>
                  <td>{(u.roles[project.id] ?? []).join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
