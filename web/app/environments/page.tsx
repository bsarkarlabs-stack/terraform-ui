import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listTargets } from "@/lib/api/projects";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string }>;

// Targets are the environments a project can change (C3-2). Read-only here; they come from the registry.
export default function EnvironmentsPage(props: Parameters<typeof EnvironmentsContent>[0]) {
  return (
    <Streamed>
      <EnvironmentsContent {...props} />
    </Streamed>
  );
}

async function EnvironmentsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const targets = await listTargets(resolved.project.slug);
  if (!targets.ok) {
    if (targets.kind === "not_found" || targets.kind === "forbidden") return <UnknownOrForbidden id={resolved.project.slug} />;
    return <ErrorState title="Environments could not be loaded. Try again in a moment." />;
  }

  return (
    <>
      <PageHeader
        title="Environments"
        subtitle="A target is one environment of one AWS account. Only targets you may see are listed."
      />
      {targets.data.length === 0 ? (
        <EmptyState title="No environments yet">An environment appears once an AWS account is referenced.</EmptyState>
      ) : (
        <TableWrap caption="Targets">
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
    </>
  );
}
