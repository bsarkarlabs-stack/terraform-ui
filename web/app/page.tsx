import Link from "next/link";
import { integrations, requests, targets } from "@/lib/mock-data";
import { StateBadge } from "@/components/StateBadge";

export default function DashboardPage() {
  const open = requests.filter((r) => !["Completed", "Failed", "Rejected"].includes(r.state));
  const recent = [...requests].sort((a, b) => b.createdAt.localeCompare(a.createdAt)).slice(0, 5);

  return (
    <>
      <h1>Dashboard</h1>
      <p className="subtitle">Project overview. All numbers below are mock data.</p>

      <div className="cards">
        <div className="card">
          <div className="label">Targets</div>
          <div className="value">{targets.length}</div>
        </div>
        <div className="card">
          <div className="label">Open requests</div>
          <div className="value">{open.length}</div>
        </div>
        <div className="card">
          <div className="label">Completed (mock)</div>
          <div className="value">{requests.filter((r) => r.state === "Completed").length}</div>
        </div>
        <div className="card">
          <div className="label">Live integrations</div>
          <div className="value">0 of {integrations.length}</div>
        </div>
      </div>

      <h2>Recent requests</h2>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Summary</th>
            <th>Target</th>
            <th>State</th>
            <th>Created</th>
          </tr>
        </thead>
        <tbody>
          {recent.map((r) => (
            <tr key={r.id}>
              <td>
                <Link href={`/requests/${r.id}`}>{r.id}</Link>
              </td>
              <td>{r.summary}</td>
              <td>{targets.find((t) => t.id === r.targetId)?.label ?? r.targetId}</td>
              <td>
                <StateBadge state={r.state} />
              </td>
              <td>{r.createdAt}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Start a change</h2>
      <div className="panel">
        <p>Create a private subnet in an existing VPC. The form checks the CIDR, AZ and route table, then previews the Terraform files.</p>
        <Link href="/catalog/subnet">Open subnet form</Link>
      </div>
    </>
  );
}
