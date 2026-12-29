import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { Alert, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string }>;

// Deployment history needs the GitHub plan and apply workflows (Stage G). Nothing is shown until then.
export default function DeploymentsPage(props: Parameters<typeof DeploymentsContent>[0]) {
  return (
    <Streamed>
      <DeploymentsContent {...props} />
    </Streamed>
  );
}

async function DeploymentsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  return (
    <>
      <PageHeader title="Deployments" subtitle="Plans and applies for this project, with who approved them." />
      <Alert tone="info">
        Deployments are not connected yet. Plan, approval and apply arrive in Stage G, after validation and the request
        branch (Stages E and F). No deployment has run.
      </Alert>
      <EmptyState title="No deployments yet">The history of plans and applies is listed here from Stage G.</EmptyState>
    </>
  );
}
