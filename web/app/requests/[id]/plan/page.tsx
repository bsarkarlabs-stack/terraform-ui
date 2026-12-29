import { notFound } from "next/navigation";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { RequestSubnav } from "@/components/RequestSubnav";
import { StateBadge } from "@/components/StateBadge";
import { Alert, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { getRequest } from "@/lib/api/requests";
import { resolveProject } from "@/lib/project-session";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status
type SearchParams = Promise<{ project?: string }>;

// Plan review needs the GitHub plan step (Stage G) and approval (Stage G). Until then this page shows a
// pending state only. No plan data is shown, and nothing here approves or rejects anything.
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
  const request = await getRequest(slug, id);
  if (!request.ok) {
    if (request.kind === "not_found") notFound();
    if (request.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This request could not be loaded. Try again in a moment." />;
  }
  const detail = request.data;

  return (
    <>
      <PageHeader
        title={`${detail.code}: plan review`}
        subtitle={`${detail.summary} · ${detail.target_key}`}
        actions={<StateBadge state={detail.state} />}
      />
      <RequestSubnav requestId={detail.code} projectSlug={slug} current="plan" />

      <EmptyState title="Plan review is not connected yet">
        A Terraform plan and the approval step arrive in Stage G. Until then, no plan is created and nothing can be
        approved or rejected from this page.
      </EmptyState>

      <Alert tone="info">Approve and reject buttons are added with the approval step (Stage G).</Alert>
    </>
  );
}
