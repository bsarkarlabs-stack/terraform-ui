import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { MemberAddForm, MemberRowActions } from "@/components/ManageForms";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listMembers } from "@/lib/api/references";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string }>;

// Project members and roles (C7-1). Project admins add and change members; the API checks every change (C7-4).
export default function UsersPage(props: Parameters<typeof UsersContent>[0]) {
  return (
    <Streamed>
      <UsersContent {...props} />
    </Streamed>
  );
}

async function UsersContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const members = await listMembers(slug);
  if (!members.ok) {
    if (members.kind === "not_found" || members.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Members could not be loaded. Try again in a moment." />;
  }
  const canManage = resolved.project.role === "admin";

  return (
    <>
      <PageHeader
        title="Users and roles"
        subtitle="Who can see and change this project. Roles apply only inside this project."
      />

      {members.data.length === 0 ? (
        <EmptyState title="No members">Add an existing user below.</EmptyState>
      ) : (
        <TableWrap caption="Project members">
          <table>
            <thead>
              <tr>
                <th>Login</th>
                <th>Name</th>
                <th>Role</th>
                {canManage && <th>Change</th>}
              </tr>
            </thead>
            <tbody>
              {members.data.map((m) => (
                <tr key={m.login}>
                  <td>{m.login}</td>
                  <td>{m.display_name}</td>
                  <td>{m.role}</td>
                  {canManage && (
                    <td>
                      <MemberRowActions slug={slug} login={m.login} role={m.role} />
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      {canManage ? (
        <section aria-labelledby="add-member">
          <h2 id="add-member">Add an existing user</h2>
          <div className="panel">
            <MemberAddForm slug={slug} />
          </div>
          <p className="hint">
            You cannot change your own role, and the last project admin cannot be removed or demoted.
          </p>
        </section>
      ) : (
        <p className="hint">Only project admins can add members or change roles.</p>
      )}
    </>
  );
}
