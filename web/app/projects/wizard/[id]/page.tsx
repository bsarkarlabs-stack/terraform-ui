import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { ProjectWizard } from "@/components/project-wizard/ProjectWizard";
import { ErrorState, PageHeader } from "@/components/ui";
import { getDraft, getWizardMeta } from "@/lib/api/project-drafts";
import { getMe } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";
import { projectQuery } from "@/lib/project-session";

// Resume or edit a saved draft. A draft that already created its project is read-only in the API.
export default function ResumeWizardPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Streamed>
      <ResumeWizardContent params={params} />
    </Streamed>
  );
}

async function ResumeWizardContent({ params }: { params: Promise<{ id: string }> }) {
  if (!(await featureEnabled("project_wizard"))) {
    return <ErrorState title="The project wizard is not enabled on this installation." />;
  }
  const { id } = await params;
  const [draft, meta, me] = await Promise.all([getDraft(id), getWizardMeta(), getMe()]);
  if (!draft.ok) return <ErrorState title="This draft was not found." />;
  if (!meta.ok) return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (draft.data.status === "created" && draft.data.project_slug) {
    // The API keeps a created draft read-only. Show where its project is instead of a form that cannot save.
    const slug = draft.data.project_slug;
    return (
      <>
        <p>
          <Link href="/projects/wizard">Back to drafts</Link>
        </p>
        <PageHeader title={draft.data.name || "Untitled draft"} subtitle="This draft created its project and is read-only." />
        <div className="panel">
          <p>
            <Link href={`/projects/${encodeURIComponent(slug)}?${projectQuery(slug)}`}>Open the project</Link>
          </p>
        </div>
      </>
    );
  }
  return (
    <>
      <p>
        <Link href="/projects/wizard">Back to drafts</Link>
      </p>
      <PageHeader title={draft.data.name || "Untitled draft"} subtitle={`Step ${draft.data.step} of 9`} />
      <ProjectWizard draft={draft.data} meta={meta.data} canCreate={me.ok && me.data.platform_admin} />
    </>
  );
}
