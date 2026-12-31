import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { ProjectWizard } from "@/components/project-wizard/ProjectWizard";
import { ErrorState, PageHeader } from "@/components/ui";
import { getWizardMeta } from "@/lib/api/project-drafts";
import { getMe } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";

export default function NewWizardPage() {
  return (
    <Streamed>
      <NewWizardContent />
    </Streamed>
  );
}

async function NewWizardContent() {
  if (!(await featureEnabled("project_wizard"))) {
    return <ErrorState title="The project wizard is not enabled on this installation." />;
  }
  const [meta, me] = await Promise.all([getWizardMeta(), getMe()]);
  if (!meta.ok) return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  return (
    <>
      <p>
        <Link href="/projects/wizard">Back to drafts</Link>
      </p>
      <PageHeader title="New project draft" subtitle="Nine steps. Save at any step." />
      <ProjectWizard draft={null} meta={meta.data} canCreate={me.ok && me.data.platform_admin} />
    </>
  );
}
