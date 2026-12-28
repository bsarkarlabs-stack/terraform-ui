import Link from "next/link";
import { Suspense } from "react";
import { EmptyState, LoadingState, MockNotice, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { lookupProject, projectRuns } from "@/lib/projects";

type SearchParams = Promise<{ project?: string }>;

export default function DeploymentsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading deployment history" />}>
      <DeploymentsContent searchParams={searchParams} />
    </Suspense>
  );
}

async function DeploymentsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const runs = [...projectRuns(found.project.id)].sort((a, b) => b.startedAt.localeCompare(a.startedAt));

  return (
    <>
      <PageHeader
        title="Deployment history"
        mock
        subtitle={`Plan and apply runs for ${found.project.name}. Each run links to the request it belongs to.`}
      />
      <MockNotice>GitHub Actions is not connected (phase M4). These rows are examples, not real workflow runs.</MockNotice>

      {runs.length === 0 ? (
        <EmptyState title="No runs yet">Runs appear once a request reaches the plan step.</EmptyState>
      ) : (
        <TableWrap caption="Deployment runs">
          <table>
            <thead>
              <tr>
                <th>Run</th>
                <th>Request</th>
                <th>Step</th>
                <th>Result</th>
                <th>Started</th>
                <th>Note</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td>{run.id}</td>
                  <td>
                    <Link href={`/requests/${run.requestId}`}>{run.requestId}</Link>
                  </td>
                  <td>{run.step}</td>
                  <td>
                    <span
                      className={`badge ${run.state === "Succeeded" ? "good" : run.state === "Failed" ? "bad" : "attention"}`}
                    >
                      {run.state}
                    </span>
                  </td>
                  <td>{run.startedAt}</td>
                  <td>{run.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
