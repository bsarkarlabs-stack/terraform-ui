import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { StateBadge } from "@/components/StateBadge";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { EmptyState, ErrorState, Kpi, PageHeader, TableWrap } from "@/components/ui";
import { listAgents, getConnections } from "@/lib/api/audit-and-connections";
import { listRequests } from "@/lib/api/requests";
import { listProjects, listTargets } from "@/lib/api/projects";
import { resolveProject } from "@/lib/project-session";
import { shortTime } from "@/lib/inventory-view";

type SearchParams = Promise<{ project?: string }>;

const CLOSED = ["Completed", "Failed", "Rejected"];

// Dashboard KPIs and lists come from the API (C4-6). Live refresh over SSE is added in C.6.
export default function DashboardPage(props: Parameters<typeof DashboardContent>[0]) {
  return (
    <Streamed>
      <DashboardContent {...props} />
    </Streamed>
  );
}

async function DashboardContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") {
    return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;
  }

  const project = resolved.project;
  const slug = project.slug;
  const enc = encodeURIComponent(slug);
  const [targets, requests, connections, agents, projects] = await Promise.all([
    listTargets(slug),
    listRequests(slug, { limit: 100 }),
    getConnections(slug),
    listAgents(slug, { pageSize: 1 }),
    listProjects(),
  ]);

  return (
    <>
      <PageHeader
        title={project.name}
        subtitle={project.description || "No description."}
        actions={
          <>
            <Link className="btn primary" href={`/requests/new?project=${enc}`}>
              New change
            </Link>
            <Link className="btn secondary" href={`/projects/${enc}/settings`}>
              Project settings
            </Link>
          </>
        }
      />

      <div className="cards">
        <Kpi label="Targets" value={targets.ok ? targets.data.length : "-"} hint="Accounts and environments" />
        {/* The request list has no total count, so these KPIs count only the first 100 requests and say so. */}
        <Kpi
          label="Open requests"
          value={requests.ok ? requests.data.filter((r) => !CLOSED.includes(r.state)).length : "-"}
          hint="Not yet completed. Counted over the first 100 requests"
        />
        <Kpi
          label="Needs correction"
          value={requests.ok ? requests.data.filter((r) => r.state === "NeedsCorrection").length : "-"}
          hint="Agent must fix and resubmit. Counted over the first 100 requests"
        />
        <Kpi
          label="Failed"
          value={requests.ok ? requests.data.filter((r) => r.state === "Failed").length : "-"}
          hint="Counted over the first 100 requests"
        />
        <Kpi
          label="Agents with a fresh heartbeat"
          value={agents.ok ? agents.data.total : "-"}
          hint="Manual Cursor IDE until background agents exist"
        />
      </div>

      <h2>Targets</h2>
      {!targets.ok ? (
        <ErrorState title="Targets could not be loaded. Try again in a moment." />
      ) : targets.data.length === 0 ? (
        <EmptyState title="No targets yet" action={{ href: `/accounts?project=${enc}`, label: "Open AWS accounts" }}>
          A target appears once an AWS account is connected by reference.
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

      <h2>Recent requests</h2>
      {!requests.ok ? (
        <ErrorState title="Change requests could not be loaded. Try again in a moment." />
      ) : requests.data.length === 0 ? (
        <EmptyState title="No change requests yet" action={{ href: `/requests/new?project=${enc}`, label: "Start a change" }}>
          Requests you submit, and requests from Cursor, appear here.
        </EmptyState>
      ) : (
        <TableWrap caption="Recent change requests">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Summary</th>
                <th>Target</th>
                <th>Origin</th>
                <th>State</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {requests.data.slice(0, 5).map((r) => (
                <tr key={r.code}>
                  <td>
                    <Link href={`/requests/${encodeURIComponent(r.code)}?project=${enc}`}>{r.code}</Link>
                  </td>
                  <td>{r.summary}</td>
                  <td>{r.target_key}</td>
                  <td>{r.origin === "cursor" ? "Cursor" : "Dashboard"}</td>
                  <td>
                    <StateBadge state={r.state} />
                  </td>
                  <td>{shortTime(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Connections</h2>
      {!connections.ok ? (
        <ErrorState title="Connections could not be loaded. Try again in a moment." />
      ) : (
        <p>
          {connections.data.aws_accounts.length} AWS account reference(s) and {connections.data.repositories.length}{" "}
          repository reference(s). Only names are stored, never secrets.{" "}
          <Link href={`/integrations?project=${enc}`}>Open integrations</Link>
        </p>
      )}

      <h2>Deployment runs</h2>
      <EmptyState title="Deployment runs are not connected yet">Runs appear here from Stage G, after approval and apply.</EmptyState>

      <h2>All projects</h2>
      {!projects.ok ? (
        <ErrorState title="Projects could not be loaded." />
      ) : (
        <div className="cards">
          {projects.data.map((p) => (
            <Link
              key={p.slug}
              className="card"
              href={`/projects/${encodeURIComponent(p.slug)}?project=${encodeURIComponent(p.slug)}`}
              aria-current={p.slug === slug ? "true" : undefined}
            >
              <div className="label">{p.role}</div>
              <div className="value" style={{ fontSize: 18 }}>
                {p.name}
              </div>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
