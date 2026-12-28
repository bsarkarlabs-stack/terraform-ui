import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { Alert, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string }>;

// Secret references only: a name and where it lives, never the value (B.8). Not built yet, so nothing is listed.
export default function SecretsPage(props: Parameters<typeof SecretsContent>[0]) {
  return (
    <Streamed>
      <SecretsContent {...props} />
    </Streamed>
  );
}

async function SecretsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  return (
    <>
      <PageHeader title="Secrets" subtitle="Where this project's secrets are kept. Only references are shown, never values." />
      <Alert tone="info">
        Secret references are not built yet. The platform never stores secret values, and this page will list only names
        and locations.
      </Alert>
      <EmptyState title="No secret references yet">Secret references are added in a later stage.</EmptyState>
    </>
  );
}
