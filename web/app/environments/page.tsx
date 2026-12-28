import { Suspense } from "react";
import { EmptyState, LoadingState, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { environmentPolicies } from "@/lib/mock-data";
import { lookupProject, projectTargets } from "@/lib/projects";

type SearchParams = Promise<{ project?: string }>;

export default function EnvironmentsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading environments" />}>
      <EnvironmentsContent searchParams={searchParams} />
    </Suspense>
  );
}

async function EnvironmentsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const targets = projectTargets(found.project.id);

  return (
    <>
      <PageHeader
        title="Environments"
        mock
        subtitle="Each environment has its own apply and approval rule. These rules are the owner's decisions (docs/decisions.md). They are shown here as text only and are not enforced yet."
      />

      {targets.length === 0 ? (
        <EmptyState title="No environments for this project">Add a target in AWS accounts first.</EmptyState>
      ) : (
        <TableWrap caption="Environment rules">
          <table>
            <thead>
              <tr>
                <th>Environment</th>
                <th>Targets in this project</th>
                <th>Apply rule</th>
                <th>Approval rule</th>
                <th>State key pattern</th>
              </tr>
            </thead>
            <tbody>
              {environmentPolicies.map((policy) => {
                const inProject = targets.filter((t) => t.environment === policy.environment);
                return (
                  <tr key={policy.environment}>
                    <td>{policy.label}</td>
                    <td>{inProject.length === 0 ? "None" : inProject.map((t) => t.label).join(", ")}</td>
                    <td>{policy.applyRule}</td>
                    <td>{policy.approvalRule}</td>
                    <td>
                      <code>{policy.stateKeyPattern}</code>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
