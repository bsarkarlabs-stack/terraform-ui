// Stage E04: the recovery timeline of one request, shown on the request detail behind the agent_recovery flag.
// Server-only data read. The API checks the flag and the project permission on every call; when it refuses (flag off,
// route not mounted, not visible) this panel renders nothing, so the request page keeps its layout.
import { TableWrap } from "@/components/ui";
import { apiGet, segment } from "@/lib/api/client";

export type RecoveryEvent = {
  id: number;
  type: string;
  agent_session_id: string | null;
  job_attempt_id: string | null;
  created_at: string;
};

export type RecoveryTimeline = {
  request_code: string;
  events: RecoveryEvent[];
  counts_by_type: Record<string, number>;
  rows: { leases?: Record<string, number>; job_attempts?: Record<string, number>; code_revisions?: number };
  rule_violations: string[];
};

const LABELS: Record<string, string> = {
  "request.claimed": "Claimed",
  "attempt.started": "Attempt started",
  "attempt.finished": "Attempt finished",
  "agent.lost": "Agent lost (heartbeat silent)",
  "lease.expired": "Lease expired",
  "request.retry_queued": "Retry queued",
  "request.diff_submitted": "Diff submitted",
  "request.released": "Released",
  "request.failed": "Failed",
};

export function eventLabel(type: string): string {
  return LABELS[type] ?? "Other recovery event";
}

function shortId(value: string | null): string {
  return value === null ? "-" : value.slice(0, 8);
}

function countsText(counts: Record<string, number> | undefined): string {
  const entries = Object.entries(counts ?? {});
  return entries.length === 0 ? "none" : entries.map(([key, n]) => `${key}: ${n}`).join(", ");
}

export function RecoveryTimelineView({ data }: { data: RecoveryTimeline }) {
  return (
    <section aria-labelledby="recovery-timeline-heading" className="card">
      <h2 id="recovery-timeline-heading">Recovery timeline</h2>
      <p className="muted">
        Simulated agent recovery, in platform event order. Event IDs are the same IDs the live stream uses.
      </p>
      {data.events.length === 0 ? (
        <p>No recovery events for this request yet.</p>
      ) : (
        <TableWrap caption="Recovery events">
          <table>
            <thead>
              <tr>
                <th scope="col">Event ID</th>
                <th scope="col">Event</th>
                <th scope="col">Session</th>
                <th scope="col">Attempt</th>
                <th scope="col">Time</th>
              </tr>
            </thead>
            <tbody>
              {data.events.map((event) => (
                <tr key={event.id}>
                  <td>{event.id}</td>
                  <td>{eventLabel(event.type)}</td>
                  <td>
                    <code title={event.agent_session_id ?? undefined}>{shortId(event.agent_session_id)}</code>
                  </td>
                  <td>
                    <code title={event.job_attempt_id ?? undefined}>{shortId(event.job_attempt_id)}</code>
                  </td>
                  <td>
                    <time dateTime={event.created_at}>{event.created_at}</time>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      <dl className="muted">
        <dt>Rows</dt>
        <dd>
          Leases: {countsText(data.rows.leases)}. Attempts: {countsText(data.rows.job_attempts)}. Code revisions:{" "}
          {data.rows.code_revisions ?? 0}.
        </dd>
        <dt>Rule check</dt>
        <dd>
          {data.rule_violations.length === 0 ? (
            "The timeline follows the recovery rules."
          ) : (
            <ul>
              {data.rule_violations.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          )}
        </dd>
      </dl>
    </section>
  );
}

// The request detail renders this with the project slug and the request code from the URL.
export async function RecoveryTimelinePanel({ slug, code }: { slug: string; code: string }) {
  let path: string;
  try {
    path = `/api/v1/projects/${segment(slug)}/requests/${segment(code)}/recovery-timeline`;
  } catch {
    return null; // a value that cannot be a path segment names no request
  }
  const result = await apiGet<RecoveryTimeline>(path);
  if (!result.ok) return null;
  return <RecoveryTimelineView data={result.data} />;
}
