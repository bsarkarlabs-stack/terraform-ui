import Link from "next/link";
import { notFound } from "next/navigation";
import { ErrorState, PageHeader } from "@/components/ui";
import { getProject } from "@/lib/api/projects";
import { featureEnabled } from "@/lib/features";
import { Ec2PilotForm } from "./Ec2PilotForm";

type Params = Promise<{ id: string }>;

export const instant = false; // blocking: notFound() gives a real 404 status

// Dedicated EC2 pilot eligibility (H02). Off by default: with the flag off the page is a real 404 and no link is shown.
// Every fact is synthetic. The check writes nothing and does not contact AWS, Git or state.
export default async function ProjectEc2PilotPage({ params }: { params: Params }) {
  if (!(await featureEnabled("ec2_pilot"))) notFound();
  const { id } = await params;
  const project = await getProject(id);
  if (!project.ok) {
    if (project.kind === "not_found" || project.kind === "forbidden") notFound();
    return <ErrorState title="This project could not be loaded. Try again in a moment." />;
  }
  const slug = project.data.slug;
  const encoded = encodeURIComponent(slug);
  return (
    <>
      <p>
        <Link href={`/projects/${encoded}?project=${encoded}`}>Back to the project</Link>
      </p>
      <PageHeader
        title="Dedicated EC2 pilot"
        subtitle="Check one dedicated EC2 stack against a synthetic existing VPC. Synthetic facts only: nothing is written or applied."
      />
      <Ec2PilotForm slug={slug} />
    </>
  );
}
