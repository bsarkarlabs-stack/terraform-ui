import { Streamed } from "@/components/Streamed";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { ChoiceGate } from "@/components/ChoiceGate";
import { SecurityGroupForm } from "@/components/SecurityGroupForm";
import { EmptyState, ErrorState, PageHeader } from "@/components/ui";
import { listTargets } from "@/lib/api/projects";
import { listSecurityGroups } from "@/lib/api/security-groups";
import { listVpcs } from "@/lib/api/subnets";
import { pickNetworkTarget } from "@/lib/network-target";
import { resolveProject } from "@/lib/project-session";
import { canCreateRequest } from "@/lib/roles";

type SearchParams = Promise<{ project?: string; target?: string }>;

// Security group in an existing VPC (A02). Targets, VPCs and groups come from the project's API.
export default function SecurityGroupPage(props: Parameters<typeof Content>[0]) {
  return (
    <Streamed>
      <Content {...props} />
    </Streamed>
  );
}

async function Content({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, target: targetParam } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  // Viewers and auditors can reach this URL directly. They get the forbidden state, not a form that cannot be sent.
  if (!canCreateRequest(resolved.project.role)) return <ForbiddenState what="create a change request" />;
  const targets = await listTargets(slug);
  if (!targets.ok) {
    if (targets.kind === "not_found" || targets.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Targets could not be loaded. Try again in a moment." />;
  }
  const [first, ...rest] = targets.data;
  if (!first) {
    return <EmptyState title="No targets yet">A security group belongs to a target. Add an AWS account first.</EmptyState>;
  }
  const { target, vpcs, unknownRequested } = await pickNetworkTarget([first, ...rest], targetParam, (key) => listVpcs(slug, key));
  if (!vpcs.ok) {
    if (vpcs.kind === "not_found") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="VPCs could not be loaded. Try again in a moment." />;
  }
  const withGroups = await Promise.all(
    vpcs.data.map(async (vpc) => {
      const groups = await listSecurityGroups(slug, target.key, vpc.id);
      return { ...vpc, groups: groups.ok ? groups.data : [] };
    }),
  );

  return (
    <>
      <PageHeader
        title="Security group in existing VPC"
        subtitle="One group with one rule. Broad ingress is denied. Review the values, then submit the request."
      />
      {unknownRequested && <p className="notice warn" role="alert">That target is not in this project. Showing {target.label}.</p>}
      <ChoiceGate
        key={target.key}
        action="/catalog/security-group"
        formLabel="Choose target"
        submitLabel="Show VPCs for this target"
        hidden={{ project: slug }}
        choices={[
          {
            name: "target",
            id: "target",
            label: "Target",
            value: target.key,
            options: targets.data.map((t) => ({ value: t.key, label: `${t.label} (${t.environment})` })),
          },
        ]}
      >
        <SecurityGroupForm key={`${slug}:${target.key}`} slug={slug} target={target} vpcs={withGroups} />
      </ChoiceGate>
    </>
  );
}
