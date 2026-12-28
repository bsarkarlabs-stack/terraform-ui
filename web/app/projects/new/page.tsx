import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { ProjectCreateForm } from "@/components/ProjectForms";
import { ForbiddenState } from "@/components/ApiStates";
import { ErrorState, PageHeader } from "@/components/ui";
import { getMe } from "@/lib/api/projects";

// Platform admins only (C2-1). The button is hidden for everyone else, and the API refuses the request anyway.
export default function NewProjectPage() {
  return (
    <Streamed>
      <NewProjectContent />
    </Streamed>
  );
}

async function NewProjectContent() {
  const me = await getMe();
  if (!me.ok) return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (!me.data.platform_admin) return <ForbiddenState what="create a project" />;

  return (
    <>
      <p>
        <Link href="/projects">Back to projects</Link>
      </p>
      <PageHeader title="Create project" subtitle="The creator becomes the project's first admin." />
      <div className="panel">
        <ProjectCreateForm />
      </div>
    </>
  );
}
