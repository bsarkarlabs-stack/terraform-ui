import Link from "next/link";
import { ForbiddenState } from "@/components/ApiStates";
import { ProjectSettingsForm } from "@/components/ProjectForms";
import { ErrorState, PageHeader } from "@/components/ui";
import { getProject } from "@/lib/api/projects";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// Project admins change these (C2-4). The API checks the role on save, so the form is not the only guard.
export default async function ProjectSettingsPage({ params }: { params: Params }) {
  const { id } = await params;
  const project = await getProject(id);
  if (!project.ok) {
    if (project.kind === "not_found" || project.kind === "forbidden") {
      return <ErrorState title="Project not found">There is no project you can open with this name.</ErrorState>;
    }
    return <ErrorState title="This project could not be loaded. Try again in a moment." />;
  }
  // Every member can read the project, so a direct URL must check the role before it offers the form.
  if (project.data.role !== "admin") return <ForbiddenState what="change the settings of this project" />;
  const slug = encodeURIComponent(project.data.slug);

  return (
    <>
      <p>
        <Link href={`/projects/${slug}?project=${slug}`}>Back to the project</Link>
      </p>
      <PageHeader title="Project settings" subtitle={`Settings for ${project.data.name}.`} />
      <div className="panel">
        <ProjectSettingsForm
          slug={project.data.slug}
          initial={{
            name: project.data.name,
            description: project.data.description,
            policyLabel: project.data.policy_label,
          }}
        />
      </div>
      <p className="hint">
        Repositories and AWS accounts are connected by reference on the <Link href={`/integrations?project=${slug}`}>integrations</Link>{" "}
        and <Link href={`/accounts?project=${slug}`}>AWS accounts</Link> pages.
      </p>
    </>
  );
}
