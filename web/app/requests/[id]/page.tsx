import Link from "next/link";
import { notFound } from "next/navigation";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { AgentLeaseHolder } from "@/components/agent-lease-holder";
import { CursorContextPanel } from "@/components/cursor-context-panel";
import { RecoveryTimelinePanel } from "@/components/recovery-timeline-panel";
import { RequestSubnav } from "@/components/RequestSubnav";
import { StateBadge } from "@/components/StateBadge";
import { DefinitionList, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { RequestPlanLink } from "@/components/request-plan-link";
import { ValidationFeedback } from "@/components/validation-feedback";
import { ValidationProgress } from "@/components/ValidationProgress";
import { listAgents } from "@/lib/api/audit-and-connections";
import { getCursorContext } from "@/lib/api/cursor-context";
import { BranchPanel } from "@/components/branch-panel";
import { WorkspacePanel } from "@/components/workspace-panel";
import { workspaceLinks } from "@/lib/workspace-links";
import { getRequest } from "@/lib/api/requests";
import { getValidationReport } from "@/lib/api/validation";
import { featureEnabled } from "@/lib/features";
import { validationFeedbackEnabled } from "@/lib/validation-feedback-flag";
import { resolveProject } from "@/lib/project-session";
import { PROGRESS_PATH, stateLabel, stateNote } from "@/lib/request-view";
import { WithdrawRequest } from "@/components/withdraw-request";
import { canWithdraw } from "@/lib/withdraw";
import { shortTime } from "@/lib/inventory-view";
import { validationSource } from "@/lib/validation-report";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status
type SearchParams = Promise<{ project?: string }>;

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
  // Flags (D-035): each is off unless the API lists it as on. The API checks the flag again on every route.
  const [found, agentList, report, feedbackOn, planOn, cursorOn, recoveryOn] = await Promise.all([
    getRequest(slug, id),
    listAgents(slug),
    getValidationReport(slug, id),
    validationFeedbackEnabled(),
    featureEnabled("plan_and_approval"),
    featureEnabled("cursor_context_panel"),
    featureEnabled("agent_recovery"),
  ]);
  if (!found.ok) {
    if (found.kind === "not_found") notFound();
    if (found.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This request could not be loaded. Try again in a moment." />;
  }
  const request = found.data;
  const cursorContext = cursorOn ? await getCursorContext(slug, request.code) : null;
  const workspace = request.workspace ? workspaceLinks(request.workspace, process.env.SBE_HOST_WORK_DIR) : null;
  const listHref = `/requests?project=${encodeURIComponent(slug)}`;
  const onPath = (PROGRESS_PATH as readonly string[]).includes(request.state);
  const note = stateNote(request.state);
  const configEntries = Object.entries(request.configuration);
  // The claiming agent's connection, from the first page of the agents list (25 per page). A holder not on that page
  // is shown by name only, with no status badge.
  const holder = agentList.ok ? agentList.data.items.find((a) => a.name === request.lease_holder) : undefined;

  return (
    <>
      <p>
        <Link href={listHref}>Back to change requests</Link>
      </p>
      <PageHeader
        title={request.code}
        subtitle={`${request.summary} · ${request.target_key} · ${request.origin === "cursor" ? "Cursor" : "Dashboard"} · ${shortTime(request.created_at)}`}
        actions={<StateBadge state={request.state} />}
      />
      <RequestSubnav requestId={request.code} projectSlug={slug} current="overview" planEnabled={planOn} />

      {request.can_withdraw ? (
        <section aria-labelledby="withdraw-heading">
          <h2 id="withdraw-heading">Withdraw</h2>
          <WithdrawRequest slug={slug} code={request.code} claimed={request.state === "Claimed"} />
        </section>
      ) : canWithdraw(request.state) ? (
        <section aria-labelledby="withdraw-heading">
          <h2 id="withdraw-heading">Withdraw</h2>
          <p className="hint">Only the request creator or a project admin can withdraw this request.</p>
        </section>
      ) : null}

      <h2>Progress</h2>
      <ol className="timeline" aria-label="Request progress">
        {PROGRESS_PATH.map((s) => (
          <li key={s} className={s === request.state ? "current" : undefined} aria-current={s === request.state ? "step" : undefined}>
            {stateLabel(s)}
          </li>
        ))}
        {!onPath && (
          <li className="current" aria-current="step">
            {stateLabel(request.state)}
          </li>
        )}
      </ol>
      {note && <p role="status">{note}</p>}
      <p>
        {request.lease_holder ? (
          <>
            Claimed by the agent{" "}
            {holder ? <AgentLeaseHolder name={request.lease_holder} agent={holder} /> : <strong>{request.lease_holder}</strong>}.
          </>
        ) : (
          <>No agent holds this request right now.</>
        )}
      </p>

      {request.base_branch ? (
        <BranchPanel
          info={{
            baseBranch: request.base_branch,
            baseSha: request.base_sha,
            featureBranch: request.feature_branch,
            workspaceMode: request.workspace_mode,
            workspaceFolder: request.workspace,
          }}
        />
      ) : null}
      {workspace ? <WorkspacePanel links={workspace} /> : null}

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
        <Link href={`/requests/${encodeURIComponent(request.code)}/diff?project=${encodeURIComponent(slug)}`} prefetch={false}>
          Open the code diff
        </Link>{" "}
        (written by the Cursor Agent, not by this portal).
      </p>

      <ValidationProgress source={report.ok ? validationSource(report.data) : { kind: "error" }} />
      {feedbackOn && <ValidationFeedback feedback={report.ok ? (report.data.feedback ?? null) : null} />}

      {cursorContext && (
        <>
          {cursorContext.ok ? (
            <CursorContextPanel view={cursorContext.data} />
          ) : (
            <EmptyState title="Cursor context could not be loaded">Try again in a moment.</EmptyState>
          )}
        </>
      )}

      <h2>Plan</h2>
      {planOn ? (
        <RequestPlanLink requestCode={request.code} projectSlug={slug} />
      ) : (
        <EmptyState title="No plan yet">A plan arrives in Stage G, after the GitHub plan step.</EmptyState>
      )}

      {recoveryOn && <RecoveryTimelinePanel slug={slug} code={request.code} />}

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
                  <td>{e.from_state ? stateLabel(e.from_state) : "-"}</td>
                  <td>{stateLabel(e.to_state)}</td>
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
