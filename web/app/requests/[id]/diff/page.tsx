import { notFound } from "next/navigation";
import { DiffView } from "@/components/DiffView";
import { RequestSubnav } from "@/components/RequestSubnav";
import { StateBadge } from "@/components/StateBadge";
import { EmptyState, MockNotice, PageHeader } from "@/components/ui";
import { requests, targets } from "@/lib/mock-data";
import { buildMockDiff, parseUnifiedDiff } from "@/lib/diff";
import { requestById, targetLabel } from "@/lib/projects";

export function generateStaticParams() {
  return requests.map((r) => ({ id: r.id }));
}

export default async function RequestDiffPage({ params }: PageProps<"/requests/[id]/diff">) {
  const { id } = await params;
  const request = requestById(id);
  if (!request) notFound();

  const target = targets.find((t) => t.id === request.targetId) ?? targets[0];
  const patch = buildMockDiff(request, target.region);
  const changed = patch ? parseUnifiedDiff(patch).filter((l) => l.kind === "add" || l.kind === "del").length : 0;

  return (
    <>
      <PageHeader
        title={`${request.id}: code diff`}
        mock
        subtitle={`${request.summary} · ${targetLabel(request.targetId)}`}
        actions={<StateBadge state={request.state} />}
      />
      <RequestSubnav requestId={request.id} current="diff" />

      {patch === null ? (
        <EmptyState title="No code yet">
          Cursor has not returned a diff for this request. The diff appears here after the agent submits one (phase M2).
        </EmptyState>
      ) : (
        <>
          <h2>Changed files</h2>
          <ul className="plain-list">
            <li>
              <code>subnet/{request.targetId}.tfvars</code> (new file, {changed} lines added)
            </li>
          </ul>

          <h2>Diff</h2>
          <DiffView patch={patch} label={`Mock diff for ${request.id}`} />
        </>
      )}

      <MockNotice>
        This diff is built from the request input, not from Cursor. The real diff is stored by the backend and checked
        before any commit (phase M3).
      </MockNotice>
    </>
  );
}
