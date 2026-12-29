import Link from "next/link";
import { EmptyState } from "./ui";
import { AgentStatusTable, type AgentRow } from "./agent-status-table";
import { DEFAULT_PAGE_SIZE, pageCount } from "../lib/agent-sessions";

// The live agent sessions of one project (E.20), one page at a time. Ended and disconnected sessions stay on the
// Integrations page history. Nothing is hidden: a page past the end says so and links to the last page.
export function AgentListView({
  projectSlug,
  agents,
  total,
  page,
  pageSize = DEFAULT_PAGE_SIZE,
}: {
  projectSlug: string;
  agents: AgentRow[];
  total: number;
  page: number;
  pageSize?: number;
}) {
  const pages = pageCount(total, pageSize);
  const href = (target: number) =>
    `/agents?project=${encodeURIComponent(projectSlug)}&page=${target}`;

  return (
    <>
      {total === 0 ? (
        <EmptyState title="No agent is connected right now">
          Manual Cursor IDE work registers an agent when it first calls the platform. Background execution is not
          configured.
        </EmptyState>
      ) : page > pages ? (
        <p className="hint">
          This page is past the last one. <Link href={href(pages)}>Go to page {pages}</Link>.
        </p>
      ) : (
        <>
          <AgentStatusTable caption="Active agent sessions" projectSlug={projectSlug} agents={agents} />
          {pages > 1 && (
            <nav aria-label="Agent pages" className="hint">
              {page > 1 && <Link href={href(page - 1)}>Previous page</Link>}
              {` Page ${page} of ${pages}. `}
              {page < pages && <Link href={href(page + 1)}>Next page</Link>}
            </nav>
          )}
        </>
      )}
      <p className="hint">
        Background execution: Background Not Configured. Earlier and disconnected sessions are on{" "}
        <Link href={`/integrations?project=${encodeURIComponent(projectSlug)}`}>Integrations</Link>.
      </p>
    </>
  );
}
