import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { ErrorState, PageHeader } from "@/components/ui";
import { listDrafts } from "@/lib/api/project-drafts";
import { featureEnabled } from "@/lib/features";

// Create Project wizard: the person's saved drafts. Off (the default) shows that the wizard is not enabled.
export default function WizardListPage() {
  return (
    <Streamed>
      <WizardListContent />
    </Streamed>
  );
}

async function WizardListContent() {
  if (!(await featureEnabled("project_wizard"))) {
    return <ErrorState title="The project wizard is not enabled on this installation." />;
  }
  const drafts = await listDrafts();
  if (!drafts.ok) return <ErrorState title="The platform API is not reachable. Try again in a moment." />;

  return (
    <>
      <p>
        <Link href="/projects">Back to projects</Link>
      </p>
      <PageHeader title="Create project" subtitle="Start a draft, save it at any step and come back to it later." />
      <p>
        <Link className="btn primary" href="/projects/wizard/new">
          Start a new draft
        </Link>
      </p>
      <div className="panel">
        <h2>Your drafts</h2>
        {drafts.data.length === 0 ? (
          <p className="hint">No drafts yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Step</th>
                <th>Status</th>
                <th>Last saved</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {drafts.data.map((draft) => (
                <tr key={draft.id}>
                  <td>{draft.name || "Untitled draft"}</td>
                  <td>{draft.step} of 9</td>
                  <td>{draft.status === "created" ? "Project created" : "Draft"}</td>
                  <td>{new Date(draft.updated_at).toLocaleString()}</td>
                  <td>
                    {draft.status === "created" && draft.project_slug ? (
                      <Link href={`/projects/${encodeURIComponent(draft.project_slug)}`}>Open project</Link>
                    ) : (
                      <Link href={`/projects/wizard/${draft.id}`}>Resume</Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
