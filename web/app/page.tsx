import Link from "next/link";
import { Suspense } from "react";
import { StateBadge } from "@/components/StateBadge";
import { EmptyState, Kpi, LoadingState, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { integrationCatalog, projects } from "@/lib/mock-data";
import {
  isOpen,
  lookupProject,
  projectHref,
  projectRequests,
  projectRuns,
  projectTargets,
  targetLabel,
} from "@/lib/projects";

type SearchParams = Promise<{ project?: string }>;

export default function DashboardPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading the dashboard" />}>
      <DashboardContent searchParams={searchParams} />
    </Suspense>
  );
}

async function DashboardContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const { project } = found;

  const targets = projectTargets(project.id);
  const requests = projectRequests(project.id);
  const runs = projectRuns(project.id);
  const recent = [...requests].sort((a, b) => b.createdAt.localeCompare(a.createdAt)).slice(0, 5);
  const recentRuns = [...runs].sort((a, b) => b.startedAt.localeCompare(a.startedAt)).slice(0, 3);
  const isEmpty = targets.length === 0 && requests.length === 0;

  return (
    <>
      <PageHeader
        title={project.name}
        subtitle={project.description}
        mock
        actions={
          <>
            <Link className="btn primary" href={projectHref("/requests/new", project.id)}>
              New change
            </Link>
            <Link className="btn secondary" href={`/projects/${project.id}/settings`}>
              Project settings
            </Link>
          </>
        }
      />

      {isEmpty ? (
        <EmptyState
          title="No targets or requests yet"
          action={{ href: `/projects/${project.id}/settings`, label: "Set up the project" }}
        >
          This project has no AWS accounts, environments or change requests. Setup is planned; nothing is connected.
        </EmptyState>
      ) : (
        <>
          <div className="cards">
            <Kpi label="Targets" value={targets.length} hint="Accounts and environments" />
            <Kpi label="Open requests" value={requests.filter(isOpen).length} />
            <Kpi
              label="Awaiting approval"
              value={requests.filter((r) => r.state === "AwaitingApproval").length}
              hint="Mock"
            />
            <Kpi label="Failed runs" value={runs.filter((r) => r.state === "Failed").length} hint="Mock" />
            <Kpi
              label="Integrations connected"
              value={`0 of ${integrationCatalog.length}`}
              hint="See Integrations"
            />
          </div>

          <h2>Targets</h2>
          <TableWrap caption="Targets for this project">
            <table>
              <thead>
                <tr>
                  <th>Target</th>
                  <th>Environment</th>
                  <th>Account (placeholder)</th>
                  <th>Source branch</th>
                  <th>Role check</th>
                </tr>
              </thead>
              <tbody>
                {targets.map((t) => (
                  <tr key={t.id}>
                    <td>{t.label}</td>
                    <td>{t.environment}</td>
                    <td>{t.accountLabel}</td>
                    <td>{t.sourceBranch}</td>
                    <td>{t.roleStatus}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>

          <h2>Recent requests</h2>
          {recent.length === 0 ? (
            <EmptyState title="No change requests yet" action={{ href: projectHref("/requests/new", project.id), label: "Start a change" }} />
          ) : (
            <TableWrap caption="Recent change requests">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Summary</th>
                    <th>Target</th>
                    <th>State</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {recent.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <Link href={`/requests/${r.id}`}>{r.id}</Link>
                      </td>
                      <td>{r.summary}</td>
                      <td>{targetLabel(r.targetId)}</td>
                      <td>
                        <StateBadge state={r.state} />
                      </td>
                      <td>{r.createdAt}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}

          <h2>Recent deployment runs</h2>
          {recentRuns.length === 0 ? (
            <EmptyState title="No deployment runs yet">GitHub Actions is not connected (phase M4).</EmptyState>
          ) : (
            <TableWrap caption="Recent deployment runs">
              <table>
                <thead>
                  <tr>
                    <th>Run</th>
                    <th>Request</th>
                    <th>Step</th>
                    <th>Result</th>
                    <th>Started</th>
                  </tr>
                </thead>
                <tbody>
                  {recentRuns.map((run) => (
                    <tr key={run.id}>
                      <td>{run.id}</td>
                      <td>
                        <Link href={`/requests/${run.requestId}`}>{run.requestId}</Link>
                      </td>
                      <td>{run.step}</td>
                      <td>{run.state}</td>
                      <td>{run.startedAt}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </>
      )}

      <h2>All projects</h2>
      <div className="cards">
        {projects.map((p) => (
          <Link key={p.id} className="card" href={`/projects/${p.id}`} aria-current={p.id === project.id ? "true" : undefined}>
            <div className="label">{p.status === "onboarding" ? "Onboarding" : "Active"}</div>
            <div className="value" style={{ fontSize: 18 }}>
              {p.name}
            </div>
          </Link>
        ))}
      </div>
    </>
  );
}
