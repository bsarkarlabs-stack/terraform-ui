import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { Alert, EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string }>;

// Status words the inventory will use once discovery exists (Stage D). They are shown as labels only.
const STATUS_WORDS = [
  "Terraform-defined",
  "Deployed",
  "Not deployed",
  "Unmanaged",
  "Pending",
  "Unverified",
] as const;

// No rows are shown. The AWS discovery service (Stage D) is not built, so there is nothing real to list (C9-2).
export default function InventoryPage(props: Parameters<typeof InventoryContent>[0]) {
  return (
    <Streamed>
      <InventoryContent {...props} />
    </Streamed>
  );
}

async function InventoryContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  return (
    <>
      <PageHeader
        title="Inventory"
        subtitle="Resources in this project's AWS accounts, and how each one relates to Terraform."
      />
      <Alert tone="info">
        Inventory is not connected yet. It needs the read-only AWS discovery service (Stage D). Until then this page shows
        no resources, and no resource is marked as deployed.
      </Alert>
      <h2>Status meanings</h2>
      <ul className="plain-list">
        {STATUS_WORDS.map((s) => (
          <li key={s}>
            <strong>{s}</strong>
          </li>
        ))}
      </ul>
    </>
  );
}
