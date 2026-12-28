import { Alert, EmptyState, PageHeader, TableWrap } from "@/components/ui";
import { PERMISSIONS, ROLES, projects, users } from "@/lib/mock-data";

export default function UsersPage() {
  return (
    <>
      <PageHeader
        title="Users and roles"
        mock
        subtitle="Who can see and change what, per project. The roles are planned. Nothing enforces them yet."
      />

      <Alert tone="warn">
        Test phase: one local identity (the owner&apos;s GitHub account) is the only user. Per-person accounts and company
        sign-in come later (D2). Do not add real people here until that step is built.
      </Alert>

      <h2>People and their roles</h2>
      {users.length === 0 ? (
        <EmptyState title="No users yet">Users are added with the identity step (D2).</EmptyState>
      ) : (
        <TableWrap caption="Users and roles">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Identity</th>
                {projects.map((p) => (
                  <th key={p.id}>{p.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>{u.displayName}</td>
                  <td>{u.identity}</td>
                  {projects.map((p) => (
                    <td key={p.id}>{(u.roles[p.id] ?? []).join(", ") || "none"}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Role permissions (planned)</h2>
      <TableWrap caption="Planned permissions by role">
        <table>
          <thead>
            <tr>
              <th>Permission</th>
              {ROLES.map((r) => (
                <th key={r}>{r}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {PERMISSIONS.map((perm) => (
              <tr key={perm.name}>
                <td>{perm.name}</td>
                {ROLES.map((r) => (
                  <td key={r}>{perm.allowed.includes(r) ? "Yes" : "No"}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <p className="hint">Rule from the architecture: the approver cannot be the requester, and approval is never a flag a user or agent sets.</p>
    </>
  );
}
