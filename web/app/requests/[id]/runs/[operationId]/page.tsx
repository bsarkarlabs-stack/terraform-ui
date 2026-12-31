import Link from "next/link";
import { notFound } from "next/navigation";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { RequestSubnav } from "@/components/RequestSubnav";
import { Alert, DefinitionList, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { getRunTimeline } from "@/lib/api/plan-review";
import { getRequest } from "@/lib/api/requests";
import { featureEnabled } from "@/lib/features";
import {
  eventLabel,
  holdNote,
  operationLabel,
  SIMULATED_BANNER,
  summaryText,
  TIMELINE_NONE,
  TIMELINE_UNAVAILABLE,
} from "@/lib/plan-review";
import { resolveProject } from "@/lib/project-session";

type Params = Promise<{ id: string; operationId: string }>;
type SearchParams = Promise<{ project?: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// Run review (G03, G04): the read-only timeline of one simulated operation. Nothing here dispatches, retries or
// releases a run. A held state needs a new corrective plan and approval, which is decided on the plan page.
export default async function RequestRunPage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
  if (!(await featureEnabled("simulated_apply"))) notFound();
  const planOn = await featureEnabled("plan_and_approval");
  const { id, operationId } = await params;
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const request = await getRequest(slug, id);
  if (!request.ok) {
    if (request.kind === "not_found") notFound();
    if (request.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This request could not be loaded. Try again in a moment." />;
  }
  const detail = request.data;
  const planHref = `/requests/${encodeURIComponent(detail.code)}/plan?project=${encodeURIComponent(slug)}`;

  const timeline = await getRunTimeline(slug, operationId);
  if (!timeline.ok) {
    if (timeline.kind === "not_found") {
      return (
        <>
          <PageHeader title={`${detail.code}: run review`} subtitle={detail.summary} />
          <RequestSubnav requestId={detail.code} projectSlug={slug} current="plan" planEnabled={planOn} />
          <EmptyState title="No run yet">{TIMELINE_NONE}</EmptyState>
        </>
      );
    }
    if (timeline.kind === "forbidden") return <ForbiddenState what="see this run" />;
    return <ErrorState title={TIMELINE_UNAVAILABLE} />;
  }
  const data = timeline.data;
  const note = holdNote(data.status);

  return (
    <>
      <p>
        <Link href={planHref}>Back to plan review</Link>
      </p>
      <PageHeader
        title={`${detail.code}: run review`}
        subtitle={`${detail.summary} · ${detail.target_key}`}
        actions={<strong>{operationLabel(data.status)}</strong>}
      />
      <RequestSubnav requestId={detail.code} projectSlug={slug} current="plan" planEnabled={planOn} />

      <Alert tone="info">{SIMULATED_BANNER}</Alert>
      {note && <p role="status">{note}</p>}

      <DefinitionList
        items={[
          ["Operation", data.operation_id],
          ["Status", operationLabel(data.status)],
        ]}
      />

      <h2>Timeline</h2>
      {data.events.length === 0 ? (
        <EmptyState title="No events yet">The timeline has no events for this operation.</EmptyState>
      ) : (
        <TableWrap caption="Operation timeline">
          <table>
            <thead>
              <tr>
                <th>Step</th>
                <th>Event</th>
                <th>Status</th>
                <th>Reason</th>
                <th>Counts</th>
              </tr>
            </thead>
            <tbody>
              {data.events.map((event) => (
                <tr key={event.seq}>
                  <td>{event.seq}</td>
                  <td>{eventLabel(event.event)}</td>
                  <td>{operationLabel(event.status)}</td>
                  <td>{event.reason ?? "-"}</td>
                  <td>{summaryText(event.summary)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
