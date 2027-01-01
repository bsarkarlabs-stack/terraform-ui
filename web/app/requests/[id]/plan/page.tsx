import Link from "next/link";
import { notFound } from "next/navigation";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { PlanDecision } from "@/components/plan-decision";
import { SimulatePlanButton } from "@/components/plan-simulate";
import { RequestSubnav } from "@/components/RequestSubnav";
import { StateBadge } from "@/components/StateBadge";
import { Alert, DefinitionList, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { getRequestPlan } from "@/lib/api/plan-review";
import { getRequest } from "@/lib/api/requests";
import { getMe } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";
import {
  canDecidePlan,
  countsSummary,
  planNote,
  planStateLabel,
  PLAN_NONE,
  PLAN_NOT_CONNECTED,
  PLAN_UNAVAILABLE,
  SIMULATED_BANNER,
} from "@/lib/plan-review";
import { resolveProject } from "@/lib/project-session";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status
type SearchParams = Promise<{ project?: string }>;

// Plan review (G02, G04). With the flag off the page keeps its pending state and offers no decision. With the flag on it
// shows the saved plan and the decision. The API decides every action. Only sanitized plan fields are shown.
export default async function RequestPlanPage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
  const { id } = await params;
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") {
    return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  }
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") {
    return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;
  }

  const slug = resolved.project.slug;
  const role = resolved.project.role;
  const request = await getRequest(slug, id);
  if (!request.ok) {
    if (request.kind === "not_found") notFound();
    if (request.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This request could not be loaded. Try again in a moment." />;
  }
  const detail = request.data;
  const planOn = await featureEnabled("plan_and_approval");

  const header = (
    <>
      <PageHeader
        title={`${detail.code}: plan review`}
        subtitle={`${detail.summary} · ${detail.target_key}`}
        actions={<StateBadge state={detail.state} />}
      />
      <RequestSubnav requestId={detail.code} projectSlug={slug} current="plan" planEnabled={planOn} />
    </>
  );

  if (!planOn) {
    return (
      <>
        {header}
        <EmptyState title="Plan review is not connected yet">
          A Terraform plan and the approval step arrive in Stage G. Until then, no plan is created and nothing can be
          approved or rejected from this page.
        </EmptyState>
        <Alert tone="info">{PLAN_NOT_CONNECTED}</Alert>
      </>
    );
  }

  const [plan, me, runsOn] = await Promise.all([
    getRequestPlan(slug, detail.code),
    getMe(),
    featureEnabled("simulated_apply"),
  ]);

  if (!plan.ok) {
    if (plan.kind === "not_found") {
      return (
        <>
          {header}
          <EmptyState title="No plan yet">{PLAN_NONE}</EmptyState>
          {runsOn && <SimulatePlanButton slug={slug} code={detail.code} />}
        </>
      );
    }
    if (plan.kind === "forbidden") {
      return (
        <>
          {header}
          <ForbiddenState what="see this plan" />
        </>
      );
    }
    return (
      <>
        {header}
        <ErrorState title={PLAN_UNAVAILABLE} />
      </>
    );
  }

  const data = plan.data;
  const note = planNote(data);
  // Without a loaded identity no decision is offered: the page cannot check self-approval.
  const decidable = me.ok && canDecidePlan({ role, login: me.data.login, plan: data });
  const diffHref = `/requests/${encodeURIComponent(detail.code)}/diff?project=${encodeURIComponent(slug)}`;

  return (
    <>
      {header}
      {data.simulated && <Alert tone="info">{SIMULATED_BANNER}</Alert>}
      {note && <p role="status">{note}</p>}

      <h2>Plan</h2>
      <DefinitionList
        items={[
          ["State", planStateLabel(data.state)],
          ["Target", data.target_key],
          ["Source commit", data.source_commit],
          ["Workflow", data.workflow_ref],
          ["Requested by", data.requested_by],
          ["Approved by", data.approved_by ?? "-"],
          ["Rejected by", data.rejected_by ?? "-"],
          ["Approval expires", data.expires_at ?? "-"],
        ]}
      />

      <h2>Changes</h2>
      <p>{countsSummary(data.counts)}</p>

      <h2>Code</h2>
      <p>
        <Link href={diffHref}>Open the code diff</Link> (written by the Cursor Agent, not by this portal).
      </p>

      {data.operation_id && runsOn && (
        <>
          <h2>Run</h2>
          <p>
            <Link href={`/requests/${encodeURIComponent(detail.code)}/runs/${encodeURIComponent(data.operation_id)}?project=${encodeURIComponent(slug)}`} prefetch={false}>
              Open the run review
            </Link>
          </p>
        </>
      )}

      {data.state === "awaiting_approval" && (
        <PlanDecision slug={slug} code={detail.code} planId={data.id} canApprove={decidable} canReject={decidable} />
      )}
    </>
  );
}
