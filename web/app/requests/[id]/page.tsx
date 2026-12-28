import Link from "next/link";
import { notFound } from "next/navigation";
import { REQUEST_STATES, requests, targets } from "@/lib/mock-data";
import { StateBadge } from "@/components/StateBadge";
import { buildSubnetTfvars } from "@/lib/subnet-hcl";

// Mock IDs are known at build time, so each detail page can be prerendered.
export function generateStaticParams() {
  return requests.map((r) => ({ id: r.id }));
}

export default async function RequestDetailPage({ params }: PageProps<"/requests/[id]">) {
  const { id } = await params;
  const request = requests.find((r) => r.id === id);
  if (!request) notFound();

  const target = targets.find((t) => t.id === request.targetId) ?? targets[0];
  const currentIndex = REQUEST_STATES.indexOf(request.state);
  // The mock timeline shows the main path; failure states are shown only when they are current.
  const path = REQUEST_STATES.filter((s) => s !== "Rejected" && s !== "Failed" && s !== "NeedsCorrection");

  return (
    <>
      <p>
        <Link href="/requests">Back to requests</Link>
      </p>
      <h1>
        {request.id} <StateBadge state={request.state} />
      </h1>
      <p className="subtitle">
        {request.summary} · {target.label} · created {request.createdAt}
      </p>

      <h2>Progress</h2>
      <ol className="timeline">
        {path.map((s) => (
          <li key={s} className={REQUEST_STATES.indexOf(s) === currentIndex ? "current" : undefined}>
            {s}
          </li>
        ))}
      </ol>

      {request.note && <div className="notice warn">{request.note}</div>}

      <h2>Input</h2>
      <table>
        <tbody>
          <tr>
            <th>VPC</th>
            <td>{request.input.vpcId}</td>
          </tr>
          <tr>
            <th>Subnet name</th>
            <td>{request.input.subnetName}</td>
          </tr>
          <tr>
            <th>CIDR</th>
            <td>{request.input.cidr}</td>
          </tr>
          <tr>
            <th>Availability zone</th>
            <td>{request.input.az}</td>
          </tr>
          <tr>
            <th>Route table</th>
            <td>{request.input.routeTableId}</td>
          </tr>
        </tbody>
      </table>

      <h2>Generated terraform.tfvars</h2>
      <pre>{buildSubnetTfvars(request.input, target.region)}</pre>

      <h2>Code diff and plan</h2>
      <div className="notice">
        Not connected yet. The Cursor diff appears in phase M2, validation results in M3, and the saved plan summary in M4.
      </div>
    </>
  );
}
