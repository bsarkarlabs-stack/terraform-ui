import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { EnvironmentTargetForm, StackForm } from "@/components/TargetForms";
import { OnboardingMapping } from "@/components/onboarding-mapping/OnboardingMapping";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { getConnections } from "@/lib/api/audit-and-connections";
import { listTargets } from "@/lib/api/projects";
import { listStacks } from "@/lib/api/stacks";
import { getSourceStacks } from "@/lib/api/source-stacks";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string }>;

// Targets are the environments a project can change (C3-2). They come from the registry. Project admins add
// environment targets and stacks below the table (GAP-2). Other roles see the tables only, including the read-only
// stack list (D-031).
export default function EnvironmentsPage(props: Parameters<typeof EnvironmentsContent>[0]) {
  return (
    <Streamed>
      <EnvironmentsContent {...props} />
    </Streamed>
  );
}

async function EnvironmentsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const [targets, stacks, detected] = await Promise.all([
    listTargets(slug),
    listStacks(slug),
    getSourceStacks(slug),
  ]);
  // A failed read is shown as guidance to reload, never as a silent empty list.
  const detectedStacks = detected.ok ? detected.data.stacks : [];
  const detectedGuidance = detected.ok
    ? detected.data.guidance
    : { reason: "The detected stacks could not be loaded. Reload this page.", layouts: [], steps: [] };
  if (!targets.ok) {
    if (targets.kind === "not_found" || targets.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Environments could not be loaded. Try again in a moment." />;
  }
  const canManage = resolved.project.role === "admin";
  // The AWS account references feed the target form. Loaded only for admins, who are the only ones who see the form.
  const connections = canManage ? await getConnections(slug) : null;

  return (
    <>
      <PageHeader
        title="Environments"
        subtitle="A target is one environment of one AWS account. Only targets you may see are listed."
      />
      <h2>Environment targets</h2>
      {targets.data.length === 0 ? (
        <EmptyState title="No environments yet">
          {canManage ? "Add the first one below." : "An environment appears once an AWS account is referenced."}
        </EmptyState>
      ) : (
        <TableWrap caption="Targets">
          <table>
            <thead>
              <tr>
                <th>Target</th>
                <th>Environment</th>
                <th>Region</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {targets.data.map((t) => (
                <tr key={t.key}>
                  <td>{t.label}</td>
                  <td>{t.environment}</td>
                  <td>{t.region_label}</td>
                  <td>{t.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Stacks</h2>
      {!stacks.ok ? (
        <ErrorState title="Stacks could not be loaded. Try again in a moment." />
      ) : stacks.data.length === 0 ? (
        <EmptyState title="No stacks yet">
          {canManage ? "Add the first one below." : "A stack appears once a project admin adds one."}
        </EmptyState>
      ) : (
        <TableWrap caption="Stacks">
          <table>
            <thead>
              <tr>
                <th>Target</th>
                <th>Source folder</th>
                <th>State key reference</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {stacks.data.map((stack) => (
                <tr key={`${stack.target_key}:${stack.source_dir}`}>
                  <td>{stack.target_key}</td>
                  <td>
                    <code>{stack.source_dir}</code>
                  </td>
                  <td>{stack.state_key_ref ?? "—"}</td>
                  <td>{stack.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      {canManage && connections?.ok && (
        <OnboardingMapping
          targets={targets.data}
          accounts={connections.data.aws_accounts}
          stacks={stacks.ok ? stacks.data : []}
        />
      )}

      {canManage && connections && (
        <section aria-labelledby="add-target">
          <h2 id="add-target">Add an environment target</h2>
          <div className="panel">
            {connections.ok ? (
              <EnvironmentTargetForm slug={slug} accounts={connections.data.aws_accounts} />
            ) : (
              <ErrorState title="AWS account references could not be loaded. Try again in a moment." />
            )}
          </div>
        </section>
      )}

      {canManage && (
        <section aria-labelledby="add-stack">
          <h2 id="add-stack">Add a stack</h2>
          <p className="hint">A stack is one Terraform folder in the verified source, for one environment target.</p>
          <div className="panel">
            <StackForm
              slug={slug}
              targets={targets.data}
              repositories={connections?.ok ? connections.data.repositories : []}
              stacks={stacks.ok ? stacks.data : []}
              detected={detectedStacks}
              guidance={detectedGuidance}
            />
          </div>
        </section>
      )}
    </>
  );
}
