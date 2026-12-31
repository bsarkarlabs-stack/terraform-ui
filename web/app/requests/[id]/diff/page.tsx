import Link from "next/link";
import { notFound } from "next/navigation";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { DiffView } from "@/components/DiffView";
import { RequestSubnav } from "@/components/RequestSubnav";
import { StateBadge } from "@/components/StateBadge";
import { Alert, EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { getRequest, getRequestDiff } from "@/lib/api/requests";
import { featureEnabled } from "@/lib/features";
import { resolveProject } from "@/lib/project-session";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status
type SearchParams = Promise<{ project?: string }>;

// The diff is the one the Cursor Agent submitted (C5-1). The portal never writes it.
export default async function RequestDiffPage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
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
  const [request, diff, planOn] = await Promise.all([
    getRequest(slug, id),
    getRequestDiff(slug, id),
    featureEnabled("plan_and_approval"),
  ]);
  if (!request.ok) {
    if (request.kind === "not_found") notFound();
    if (request.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="This request could not be loaded. Try again in a moment." />;
  }
  const detail = request.data;

  return (
    <>
      <PageHeader
        title={`${detail.code}: code diff`}
        subtitle={`${detail.summary} · ${detail.target_key}`}
        actions={<StateBadge state={detail.state} />}
      />
      <RequestSubnav requestId={detail.code} projectSlug={slug} current="diff" planEnabled={planOn} />

      {!diff.ok ? (
        <ErrorState title="The code diff could not be loaded. Try again in a moment." />
      ) : diff.data.revision === null ? (
        detail.lease_holder ? (
          // A lease is active: an agent has claimed the request and may still be working on it (C5-2).
          <EmptyState title="Claim in progress">
            The Cursor Agent {detail.lease_holder} has claimed this request. Its diff appears here after the agent submits one.
          </EmptyState>
        ) : (
          <EmptyState title="No code yet">
            The Cursor Agent has not submitted a diff for this request. It appears here after the agent submits one.
          </EmptyState>
        )
      ) : (
        <>
          <p className="hint">
            Written by {diff.data.made_by}, attempt {diff.data.revision}. Request origin: {detail.origin === "cursor" ? "Cursor" : "Dashboard"}.{" "}
            <Link href={`/requests/${encodeURIComponent(detail.code)}?project=${encodeURIComponent(slug)}`}>
              Back to the request
            </Link>
          </p>

          {diff.data.truncated && (
            <Alert tone="warn">The diff is longer than the display limit, so only the first part is shown.</Alert>
          )}
          {diff.data.redacted_lines > 0 && (
            <Alert tone="info">
              {diff.data.redacted_lines} line(s) looked like secrets and were replaced before display.
            </Alert>
          )}

          <h2>Changed files</h2>
          <TableWrap caption="Changed files">
            <table>
              <thead>
                <tr>
                  <th>File</th>
                </tr>
              </thead>
              <tbody>
                {diff.data.changed_files.map((f) => (
                  <tr key={f}>
                    <td>
                      <code>{f}</code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>

          <h2>Diff</h2>
          {diff.data.diff.trim() === "" ? (
            <EmptyState title="The diff is empty">The stored diff has no lines to show.</EmptyState>
          ) : (
            <DiffView patch={diff.data.diff} label={`Code diff for ${detail.code}`} />
          )}
        </>
      )}
    </>
  );
}
