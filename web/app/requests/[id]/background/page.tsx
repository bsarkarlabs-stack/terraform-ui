import Link from "next/link";
import { notFound } from "next/navigation";
import { BackgroundJobPanel } from "@/components/background-job/BackgroundJobPanel";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { getBackgroundJob } from "@/lib/api/background-jobs";
import { getRequest } from "@/lib/api/requests";
import type { BackgroundJob } from "@/lib/background-job";
import { featureEnabled } from "@/lib/features";
import { resolveProject } from "@/lib/project-session";

type Params = Promise<{ id: string }>;
type SearchParams = Promise<{ project?: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// J01: the simulated background job of one request. Off by default (flag background_runs): with the flag off the page is
// a real 404. Nothing here starts real unattended work; the panel queues, runs or cancels simulated jobs only.
export default async function RequestBackgroundPage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
  if (!(await featureEnabled("background_runs"))) notFound();
  const { id } = await params;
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
  const code = request.data.code;

  // A request with no job yet answers 404 from the API: that is "no job", not an error.
  const job = await getBackgroundJob(slug, code);
  let initial: BackgroundJob | null = null;
  if (job.ok) initial = job.data;
  else if (job.kind !== "not_found") return <ErrorState title="The background job could not be loaded. Try again in a moment." />;

  const backHref = `/requests/${encodeURIComponent(code)}?project=${encodeURIComponent(slug)}`;
  return (
    <>
      <p>
        <Link href={backHref}>Back to the request</Link>
      </p>
      <PageHeader title="Background job" subtitle={`Request ${code}`} />
      <BackgroundJobPanel slug={slug} code={code} initial={initial} />
    </>
  );
}
