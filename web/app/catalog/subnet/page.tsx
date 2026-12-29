import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { SubnetForm } from "@/components/SubnetForm";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { listVpcs } from "@/lib/api/subnets";
import { listTargets } from "@/lib/api/projects";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string; target?: string }>;

// Subnet in an existing VPC (C9-1). Targets and VPCs come from the project's API. The check is done by the API.
export default function SubnetFormPage(props: Parameters<typeof SubnetFormContent>[0]) {
  return (
    <Streamed>
      <SubnetFormContent {...props} />
    </Streamed>
  );
}

async function SubnetFormContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, target: targetParam } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const targets = await listTargets(slug);
  if (!targets.ok) {
    if (targets.kind === "not_found" || targets.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Targets could not be loaded. Try again in a moment." />;
  }
  const target = targets.data.find((t) => t.key === targetParam) ?? targets.data[0];
  if (!target) {
    return <EmptyState title="No targets yet">A subnet is checked against a target. Add an AWS account first.</EmptyState>;
  }
  const vpcs = await listVpcs(slug, target.key);
  if (!vpcs.ok) {
    if (vpcs.kind === "not_found") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="VPCs could not be loaded. Try again in a moment." />;
  }

  return (
    <>
      <PageHeader
        title="Private subnet in existing VPC"
        subtitle="Fill in the form. The platform checks the values and previews the Terraform files. Nothing is created here."
      />
      <SubnetForm slug={slug} targets={targets.data} target={target} vpcs={vpcs.data} />
    </>
  );
}
