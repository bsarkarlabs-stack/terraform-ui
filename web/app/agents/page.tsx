import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { AgentListView } from "@/components/agent-list-view";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { listAgents } from "@/lib/api/audit-and-connections";
import { DEFAULT_PAGE_SIZE, parsePage } from "@/lib/agent-sessions";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string; page?: string }>;

// Cursor agents of the selected project (E.20). Status is shown as the API reports it: Connected, Busy, Failed or
// Background Not Configured. Disconnected and ended sessions are on the Integrations page history.
export default function AgentsPage(props: Parameters<typeof AgentsContent>[0]) {
  return (
    <Streamed>
      <AgentsContent {...props} />
    </Streamed>
  );
}

async function AgentsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, page } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const requested = parsePage(page);
  const live = await listAgents(slug, { page: requested, pageSize: DEFAULT_PAGE_SIZE });
  if (!live.ok) {
    if (live.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Agents could not be loaded. Try again in a moment." />;
  }

  return (
    <>
      <PageHeader title="Agents" subtitle="Cursor agents that work on this project's requests. Each status is shown as it is." />
      <AgentListView projectSlug={slug} agents={live.data.items} total={live.data.total} page={requested} />
    </>
  );
}
