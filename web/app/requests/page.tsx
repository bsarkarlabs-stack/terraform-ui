import Link from "next/link";
import { requests, targets } from "@/lib/mock-data";
import { StateBadge } from "@/components/StateBadge";

export default function RequestsPage() {
  const rows = [...requests].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  return (
    <>
      <h1>Change requests</h1>
      <p className="subtitle">Mock requests only. Nothing here changes AWS or Git.</p>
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
          {rows.map((r) => (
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
    </>
  );
}
