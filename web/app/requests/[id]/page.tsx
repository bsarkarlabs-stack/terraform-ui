import Link from "next/link";
import { notFound } from "next/navigation";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { RequestSubnav } from "@/components/RequestSubnav";
import { StateBadge } from "@/components/StateBadge";
import { DefinitionList, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { connectionBadgeClass, connectionLabel } from "@/lib/agent-status";
import { listAgents } from "@/lib/api/audit-and-connections";
import { getRequest } from "@/lib/api/requests";
import { resolveProject } from "@/lib/project-session";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status
type SearchParams = Promise<{ project?: string }>;

// The main path of a request. Failure states are shown only when they are the current state.
const PROGRESS_PATH = ["Pending", "Claimed", "CodeReady", "Validated", "Completed"] as const;

function configValue(value: unknown): string {
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return String(value);
  return JSON.stringify(value);
}

// Not awaited inside a Suspense boundary, so notFound() returns a real 404 status (not a soft 404).
export default async function RequestDetailPage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
  const { id } = await params;
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") {
    return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  }
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") {
    return (
      <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>
    );
  }

  const slug = resolved.project.slug;
  const [found, agentList] = await Promise.all([getRequest(slug, id), listAgents(slug)]);
  if (!found.ok) {
    if (found.kind === "not_found") notFound();
    if (found.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This request could not be loaded. Try again in a moment." />;
  }
  const request = found.data;
  const listHref = `/requests?project=${encodeURIComponent(slug)}`;
  const onPath = (PROGRESS_PATH as readonly string[]).includes(request.state);
  const configEntries = Object.entries(request.configuration);
  // The claiming agent's connection, from the agents list. A holder that is not in the list shows no badge.
  const holder = agentList.ok ? agentList.data.find((a) => a.name === request.lease_holder) : undefined;
  const holderConnection = holder ? connectionLabel(holder, true) : null;

  return (
    <>
      <p>
        <Link href={listHref}>Back to change requests</Link>
      </p>
      <PageHeader
        title={request.code}
        subtitle={`${request.summary} · ${request.target_key} · ${request.origin === "cursor" ? "Cursor" : "Dashboard"} · ${request.created_at}`}
        actions={<StateBadge state={request.state} />}
      />
      <RequestSubnav requestId={request.code} projectSlug={slug} current="overview" />

      <h2>Progress</h2>
      <ol className="timeline" aria-label="Request progress">
        {PROGRESS_PATH.map((s) => (
          <li key={s} className={s === request.state ? "current" : undefined}>
            {s}
          </li>
        ))}
        {!onPath && (
          <li className="current" aria-current="step">
            {request.state}
          </li>
        )}
      </ol>
      <p>
        {request.lease_holder ? (
          <>
            Claimed by the agent <strong>{request.lease_holder}</strong>
            {holderConnection && (
              <>
                {" "}
                <span className={connectionBadgeClass(holderConnection)}>{holderConnection}</span>
              </>
            )}
            .
          </>
        ) : (
          <>No agent holds this request right now.</>
        )}
      </p>

      <h2>Request</h2>
      <DefinitionList
        items={[
          ["Operation", request.operation],
          ["Resource type", request.resource_type],
          ["Target", request.target_key],
          ["Origin", request.origin === "cursor" ? "Cursor" : "Dashboard"],
        ]}
      />

      <h2>Configuration</h2>
      {configEntries.length === 0 ? (
        <EmptyState title="No configuration">This request has no configuration values.</EmptyState>
      ) : (
        <DefinitionList items={configEntries.map(([key, value]) => [key, configValue(value)])} />
      )}

      <h2>Code diff</h2>
      <p>
        <Link href={`/requests/${encodeURIComponent(request.code)}/diff?project=${encodeURIComponent(slug)}`}>
          Open the code diff
        </Link>{" "}
        (written by the Cursor Agent, not by this portal).
      </p>

      <h2>Checks</h2>
      <EmptyState title="Checks are not built yet">
        Validation checks arrive in Stage F, after the Cursor Agent submits a diff.
      </EmptyState>

      <h2>Plan</h2>
      <EmptyState title="No plan yet">A plan arrives in Stage G, after the GitHub plan step.</EmptyState>

      <h2>History</h2>
      {request.history.length === 0 ? (
        <EmptyState title="No events recorded">The request history appears here once the request has events.</EmptyState>
      ) : (
        <TableWrap caption="Request history">
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>Who</th>
                <th>From</th>
                <th>To</th>
                <th>Reason</th>
              </tr>
            </thead>
            <tbody>
              {request.history.map((e, i) => (
                <tr key={`${e.at}-${i}`}>
                  <td>{e.at}</td>
                  <td>{e.actor_id}</td>
                  <td>{e.from_state ?? "-"}</td>
                  <td>{e.to_state}</td>
                  <td>{e.reason ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
