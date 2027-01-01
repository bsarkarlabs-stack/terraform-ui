import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { AwsAccountForm, RepositoryForm } from "@/components/ManageForms";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { getConnections } from "@/lib/api/audit-and-connections";
import { listConnections } from "@/lib/api/connections";
import { listSourceNames } from "@/lib/api/references";
import { LinkSourceForm } from "@/components/accounts/LinkSourceForm";
import { featureEnabled } from "@/lib/features";
import { getAwsProfileStatus, PROFILE_STATE_TEXT } from "@/lib/api/aws-profile";
import { resolveProject } from "@/lib/project-session";
import { ConnectionTests } from "./ConnectionTests";

type SearchParams = Promise<{ project?: string }>;

// AWS accounts and repositories, by reference only (C3-1). Only project admins see the add forms.
export default function AccountsPage(props: Parameters<typeof AccountsContent>[0]) {
  return (
    <Streamed>
      <AccountsContent {...props} />
    </Streamed>
  );
}

async function AccountsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const connections = await getConnections(slug);
  if (!connections.ok) {
    if (connections.kind === "not_found" || connections.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Connections could not be loaded. Try again in a moment." />;
  }
  const canManage = resolved.project.role === "admin";
  const testsOn = await featureEnabled("connection_tests");
  const savedConnections = testsOn ? await listConnections(slug) : null;
  const sourceNames = canManage ? await listSourceNames(slug) : null;
  const profilesOn = await featureEnabled("aws_profile_status");
  const profileStatus = profilesOn ? await getAwsProfileStatus(slug) : null;
  const profileByLabel = new Map(
    profileStatus && profileStatus.ok ? profileStatus.data.accounts.map((a) => [a.label, a.profile_state]) : [],
  );

  return (
    <>
      <PageHeader
        title="AWS accounts"
        subtitle="Accounts and repositories are stored as references only. No account numbers, role ARNs or secrets are kept here."
      />

      <h2>AWS accounts</h2>
      {connections.data.aws_accounts.length === 0 ? (
        <EmptyState title="No AWS account reference yet">
          {canManage ? "Add one below." : "A project admin adds account references."}
        </EmptyState>
      ) : (
        <TableWrap caption="AWS account references">
          <table>
            <thead>
              <tr>
                <th>Label</th>
                <th>Environment</th>
                <th>Connection</th>
                <th>Status</th>
                {profilesOn ? <th>Local AWS profile</th> : null}
              </tr>
            </thead>
            <tbody>
              {connections.data.aws_accounts.map((a) => (
                <tr key={a.label}>
                  <td>{a.label}</td>
                  <td>{a.environment}</td>
                  <td>{a.connection_status}</td>
                  <td>{a.status}</td>
                  {profilesOn ? (
                    <td>{profileByLabel.get(a.label) ? PROFILE_STATE_TEXT[profileByLabel.get(a.label)!] : "Unknown"}</td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      {profilesOn ? (
        <p>
          Profile mapping: set SBE_AWS_PROFILES_HOST_FILE in the local .env to a JSON file outside the repository, with{" "}
          <code>{'{"profiles": {"<read role reference>": {"profile": "<local AWS CLI profile name>"}}}'}</code>. The
          platform stores the reference only. Credentials stay in your AWS CLI configuration on this machine.
        </p>
      ) : null}
      {canManage && (
        <section aria-labelledby="add-account">
          <h2 id="add-account">Add an AWS account reference</h2>
          <div className="panel">
            <AwsAccountForm slug={slug} />
          </div>
        </section>
      )}

      <h2>Repositories</h2>
      {connections.data.repositories.length === 0 ? (
        <EmptyState title="No repository reference yet">
          {canManage ? "Add one below." : "A project admin adds repository references."}
        </EmptyState>
      ) : (
        <TableWrap caption="Repository references">
          <table>
            <thead>
              <tr>
                <th>Label</th>
                <th>Repository</th>
                <th>Default branch</th>
                <th>Status</th>
                <th>Linked source</th>
              </tr>
            </thead>
            <tbody>
              {connections.data.repositories.map((r) => (
                <tr key={r.repo_ref}>
                  <td>{r.label}</td>
                  <td>
                    <code>{r.repo_ref}</code>
                  </td>
                  <td>{r.default_branch}</td>
                  <td>{r.status}</td>
                  <td>
                    {canManage && sourceNames?.ok ? (
                      <LinkSourceForm slug={slug} label={r.label} current={r.source_name} names={sourceNames.data.names} />
                    ) : (
                      (r.source_name ?? "Not linked")
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      {canManage && (
        <section aria-labelledby="add-repo">
          <h2 id="add-repo">Add a repository reference</h2>
          <div className="panel">
            <RepositoryForm slug={slug} />
          </div>
        </section>
      )}
      {testsOn && canManage && savedConnections && !savedConnections.ok && (
        <ErrorState title="Connection references could not be loaded. Try again in a moment." />
      )}
      {testsOn && canManage && savedConnections?.ok && (
        <div className="panel">
          <ConnectionTests slug={slug} initial={savedConnections.data} />
        </div>
      )}
    </>
  );
}
