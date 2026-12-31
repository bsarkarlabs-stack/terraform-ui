import Link from "next/link";
import { notFound } from "next/navigation";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { RequestSubnav } from "@/components/RequestSubnav";
import { RunRetry } from "@/components/run-retry";
import { Alert, DefinitionList, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { getRequestRun } from "@/lib/api/plan-review";
import { getRequest } from "@/lib/api/requests";
import { featureEnabled } from "@/lib/features";
import { canRetryRun, runNote, runStateLabel, RUN_UNAVAILABLE, SIMULATED_BANNER } from "@/lib/plan-review";
import { resolveProject } from "@/lib/project-session";

type Params = Promise<{ id: string; runId: string }>;
type SearchParams = Promise<{ project?: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// Run review (G04). The run is simulated (G03): no Terraform apply runs. With the flag off the route answers 404.
export default async function RequestRunPage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
  if (!(await featureEnabled("simulated_apply"))) notFound();
  const { id, runId } = await params;
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const role = resolved.project.role;
  const request = await getRequest(slug, id);
  if (!request.ok) {
    if (request.kind === "not_found") notFound();
    if (request.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This request could not be loaded. Try again in a moment." />;
  }
  const detail = request.data;

  const run = await getRequestRun(slug, detail.code, runId);
  if (!run.ok) {
    if (run.kind === "not_found") {
      return <EmptyState title="No run yet">This run is not recorded for this request, or it has not started.</EmptyState>;
    }
    if (run.kind === "forbidden") return <ForbiddenState what="see this run" />;
    return <ErrorState title={RUN_UNAVAILABLE} />;
  }
  const data = run.data;
  const note = runNote(data);

  return (
    <>
      <p>
        <Link href={`/requests/${encodeURIComponent(detail.code)}/plan?project=${encodeURIComponent(slug)}`}>
          Back to plan review
        </Link>
      </p>
      <PageHeader
        title={`${detail.code}: run ${data.id}`}
        subtitle={`${detail.summary} · ${data.target_key}`}
        actions={<strong>{runStateLabel(data.state)}</strong>}
      />
      <RequestSubnav requestId={detail.code} projectSlug={slug} current="plan" />

      {data.simulated && <Alert tone="info">{SIMULATED_BANNER}</Alert>}
      {note && <p role="status">{note}</p>}

      <DefinitionList
        items={[
          ["Target", data.target_key],
          ["Plan", data.plan_id],
          ["Attempt", String(data.attempt)],
          ["Started", data.started_at ?? "-"],
          ["Finished", data.finished_at ?? "-"],
        ]}
      />

      <h2>Summary</h2>
      {data.summary ? <p>{data.summary}</p> : <EmptyState title="No summary yet">The run has not written a summary.</EmptyState>}

      {canRetryRun({ role, run: data }) && (
        <section aria-labelledby="run-retry-title" className="panel">
          <h2 id="run-retry-title">Retry</h2>
          <p className="hint">A retry starts a new attempt. It does not repeat a finished operation.</p>
          <RunRetry slug={slug} code={detail.code} runId={data.id} />
        </section>
      )}
    </>
  );
}
