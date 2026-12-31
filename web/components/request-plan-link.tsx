// G04 link from the request page to the plan review. The page renders it only when the plan_and_approval flag is on
// (D-035). The plan page itself checks the flag again and makes the decision. This component has no decision control.
import Link from "next/link";

export function RequestPlanLink({ requestCode, projectSlug }: { requestCode: string; projectSlug: string }) {
  const href = `/requests/${encodeURIComponent(requestCode)}/plan?project=${encodeURIComponent(projectSlug)}`;
  return (
    <p>
      <Link href={href} prefetch={false}>Open the plan review</Link>. The saved plan and its approval are shown there.
    </p>
  );
}
