import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { getMe, listProjects } from "@/lib/api/projects";

// Projects you are a member of (B.2). The create button is shown to platform admins only; the API checks again.
export default function ProjectsPage() {
  return (
    <Streamed>
      <ProjectsContent />
    </Streamed>
  );
}

async function ProjectsContent() {
  const [listed, me] = await Promise.all([listProjects(), getMe()]);
  if (!listed.ok) return <ErrorState title="Projects could not be loaded. Try again in a moment." />;
  const canCreate = me.ok && me.data.platform_admin;

  return (
    <>
      <PageHeader
        title="Projects"
        subtitle="Each project has its own AWS accounts, environments, source repository and users. Data is never shared between projects."
        actions={
          canCreate ? (
            <Link className="btn primary" href="/projects/new">
              Create project
            </Link>
          ) : undefined
        }
      />

      {listed.data.length === 0 ? (
        <EmptyState title="You are not in any project yet">
          {canCreate ? "Create the first project to get started." : "Ask a platform admin to add you to a project."}
        </EmptyState>
      ) : (
        <TableWrap caption="Projects you belong to">
          <table>
            <thead>
              <tr>
                <th>Project</th>
                <th>Your role</th>
                <th>Description</th>
              </tr>
            </thead>
            <tbody>
              {listed.data.map((p) => (
                <tr key={p.slug}>
                  <td>
                    <Link href={`/projects/${encodeURIComponent(p.slug)}`}>{p.name}</Link>
                  </td>
                  <td>{p.role}</td>
                  <td>{p.description || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
