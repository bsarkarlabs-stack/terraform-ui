import { notFound } from "next/navigation";
import { RequestSubnav } from "@/components/RequestSubnav";
import { StateBadge } from "@/components/StateBadge";
import { Alert, EmptyState, Kpi, MockNotice, PageHeader, TableWrap } from "@/components/ui";
import { environmentPolicies, requests, targets } from "@/lib/mock-data";
import { requestById, targetLabel } from "@/lib/projects";

export function generateStaticParams() {
  return requests.map((r) => ({ id: r.id }));
}

export default async function RequestPlanPage({ params }: PageProps<"/requests/[id]/plan">) {
  const { id } = await params;
  const request = requestById(id);
  if (!request) notFound();

  const target = targets.find((t) => t.id === request.targetId) ?? targets[0];
  const policy = environmentPolicies.find((p) => p.environment === target.environment);
  const plan = request.plan;
  const canDecide = request.state === "AwaitingApproval";

  return (
    <>
      <PageHeader
        title={`${request.id}: plan review`}
        mock
        subtitle={`${request.summary} · ${targetLabel(request.targetId)} (${target.environment})`}
        actions={<StateBadge state={request.state} />}
      />
      <RequestSubnav requestId={request.id} current="plan" />

      {!plan ? (
        <EmptyState title="No plan for this request">
          A plan is created by the GitHub plan workflow after the code is committed (phase M4).
        </EmptyState>
      ) : (
        <>
          <div className="cards">
            <Kpi label="To add" value={plan.add} />
            <Kpi label="To change" value={plan.change} />
            <Kpi label="To destroy" value={plan.destroy} />
          </div>

          <h2>Resources</h2>
          <TableWrap caption="Planned resource actions">
            <table>
              <thead>
                <tr>
                  <th>Address</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {plan.resources.map((r) => (
                  <tr key={r}>
                    <td>
                      <code>{r.split(" (")[0]}</code>
                    </td>
                    <td>{r.includes("(create)") ? "create" : r.includes("(update)") ? "update" : "other"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>

          <h2>Source and rule</h2>
          <dl className="kv">
            <div className="kv-row">
              <dt>Commit (mock reference)</dt>
              <dd>
                <code>{plan.commit}</code>
              </dd>
            </div>
            <div className="kv-row">
              <dt>Target account</dt>
              <dd>{target.accountLabel} (placeholder)</dd>
            </div>
            <div className="kv-row">
              <dt>Approval rule</dt>
              <dd>{policy?.approvalRule ?? "Not set"}</dd>
            </div>
          </dl>

          <h2>Decision</h2>
          {canDecide ? (
            <Alert tone="info">
              A human approver must decide. The requester cannot approve their own request. Approve and reject are not
              connected yet (phase M5).
            </Alert>
          ) : (
            <Alert tone="info">
              No decision is open. The current state is {request.state}.
            </Alert>
          )}
          <p>
            <span className="button-disabled" aria-disabled="true" title="Needs the approval step (phase M5)">
              Approve (not connected)
            </span>{" "}
            <span className="button-disabled" aria-disabled="true" title="Needs the approval step (phase M5)">
              Reject (not connected)
            </span>
          </p>
        </>
      )}

      <MockNotice>The plan is an example. No Terraform plan was run and nothing was applied.</MockNotice>
    </>
  );
}
