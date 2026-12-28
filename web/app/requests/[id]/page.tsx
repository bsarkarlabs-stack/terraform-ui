import Link from "next/link";
import { notFound } from "next/navigation";
import { StateBadge } from "@/components/StateBadge";
import { DefinitionList, EmptyState, MockNotice, PageHeader, TableWrap } from "@/components/ui";
import { REQUEST_STATES, auditEvents, requests, targets } from "@/lib/mock-data";
import { projectHref, requestById, targetLabel } from "@/lib/projects";
import { buildSubnetTfvars } from "@/lib/subnet-hcl";
import { RequestSubnav } from "@/components/RequestSubnav";

// Mock IDs are known at build time, so each detail page can be prerendered.
export function generateStaticParams() {
  return requests.map((r) => ({ id: r.id }));
}

export default async function RequestDetailPage({ params }: PageProps<"/requests/[id]">) {
  const { id } = await params;
  const request = requestById(id);
  if (!request) notFound();

  const target = targets.find((t) => t.id === request.targetId) ?? targets[0];
  const currentIndex = REQUEST_STATES.indexOf(request.state);
  // The timeline shows the main path. Failure states appear only when they are the current state.
  const path = REQUEST_STATES.filter((s) => s !== "Rejected" && s !== "Failed" && s !== "NeedsCorrection");
  const history = auditEvents.filter((e) => e.subject === request.id);

  return (
    <>
      <p>
        <Link href={projectHref("/requests", request.projectId)}>Back to change requests</Link>
      </p>
      <PageHeader
        title={request.id}
        mock
        subtitle={`${request.summary} · ${targetLabel(request.targetId)} · requested by ${request.requestedBy} · ${request.createdAt}`}
        actions={<StateBadge state={request.state} />}
      />
      <RequestSubnav requestId={request.id} current="overview" />

      <h2>Progress</h2>
      <ol className="timeline" aria-label="Request progress">
        {path.map((s) => (
          <li key={s} className={REQUEST_STATES.indexOf(s) === currentIndex ? "current" : undefined}>
            {s}
          </li>
        ))}
      </ol>

      {request.note && <div className="notice warn">{request.note}</div>}

      <h2>Checks</h2>
      {!request.checks || request.checks.length === 0 ? (
        <EmptyState title="No checks have run yet">
          Checks run after Cursor returns a diff (phase M3). Nothing has been checked for this request.
        </EmptyState>
      ) : (
        <TableWrap caption="Validation checks">
          <table>
            <thead>
              <tr>
                <th>Check</th>
                <th>Result</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {request.checks.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td>
                    <span className={`badge ${c.result === "pass" ? "good" : "bad"}`}>{c.result}</span>
                  </td>
                  <td>{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <h2>Input</h2>
      <DefinitionList
        items={[
          ["VPC", request.input.vpcId],
          ["Subnet name", request.input.subnetName],
          ["CIDR", request.input.cidr],
          ["Availability zone", request.input.az],
          ["Route table", request.input.routeTableId],
          ["Target", `${target.label} (${target.environment})`],
        ]}
      />

      <h2>Generated terraform.tfvars</h2>
      <pre tabIndex={0} role="region" aria-label="Generated terraform.tfvars">
        {buildSubnetTfvars(request.input, target.region)}
      </pre>

      <h2>Plan summary</h2>
      {request.plan ? (
        <p>
          {request.plan.add} to add, {request.plan.change} to change, {request.plan.destroy} to destroy.{" "}
          <Link href={`/requests/${request.id}/plan`}>Open the plan review</Link>
        </p>
      ) : (
        <EmptyState title="No plan yet">A plan appears here after the GitHub plan step (phase M4).</EmptyState>
      )}

      <h2>History</h2>
      {history.length === 0 ? (
        <EmptyState title="No events recorded">Events are stored in the audit log once the backend exists.</EmptyState>
      ) : (
        <TableWrap caption="Request history">
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>Who</th>
                <th>Action</th>
                <th>Outcome</th>
              </tr>
            </thead>
            <tbody>
              {history.map((e) => (
                <tr key={`${e.at}-${e.action}`}>
                  <td>{e.at}</td>
                  <td>{e.actor}</td>
                  <td>{e.action}</td>
                  <td>{e.outcome}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}

      <MockNotice>History and plan are examples. They are not read from the backend or from GitHub.</MockNotice>
    </>
  );
}
