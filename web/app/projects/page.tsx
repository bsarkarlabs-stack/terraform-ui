import Link from "next/link";
import { EmptyState, PageHeader, TableWrap } from "@/components/ui";
import { projects } from "@/lib/mock-data";
import { isOpen, projectRequests, projectTargets } from "@/lib/projects";

export default function ProjectsPage() {
  return (
    <>
      <PageHeader
        title="Projects"
        mock
        subtitle="Each project has its own AWS accounts, environments, source repository and users. Data is never shared between projects."
        actions={
          <span className="button-disabled" aria-disabled="true" title="Needs the backend (phase B)">
            Create project (not connected)
          </span>
        }
      />

      {projects.length === 0 ? (
        <EmptyState title="No projects yet">Create the first project once the backend is connected.</EmptyState>
      ) : (
        <TableWrap caption="Projects">
          <table>
            <thead>
              <tr>
                <th>Project</th>
                <th>Status</th>
                <th>Targets</th>
                <th>Open requests</th>
                <th>Source repository</th>
              </tr>
            </thead>
            <tbody>
              {projects.map((p) => (
                <tr key={p.id}>
                  <td>
                    <Link href={`/projects/${p.id}`}>{p.name}</Link>
                    <div className="hint">{p.description}</div>
                  </td>
                  <td>{p.status === "onboarding" ? "Onboarding" : "Active"}</td>
                  <td>{projectTargets(p.id).length}</td>
                  <td>{projectRequests(p.id).filter(isOpen).length}</td>
                  <td>{p.sourceRepo}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
