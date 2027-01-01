"use client";

// J01 background run panel (feature background_runs). Shows the request's latest simulated job and its attempts, and
// offers queue, run and cancel only when the job's state allows it. The API decides every rule; a refusal is shown
// as the fixed wording from the server action.
import { useState } from "react";
import { cancelJobAction, queueJobAction, refreshJobAction, runJobAction } from "@/app/requests/[id]/background/actions";
import { Alert, TableWrap } from "@/components/ui";
import {
  canCancel,
  canQueue,
  canRun,
  jobStatusLabel,
  runReasonLabel,
  SIMULATED_NOTE,
  type BackgroundJob,
} from "@/lib/background-job";

type Props = { slug: string; code: string; initial: BackgroundJob | null };
type Message = { tone: "info" | "success" | "error" | "warn"; text: string };

export function BackgroundJobPanel({ slug, code, initial }: Props) {
  const [job, setJob] = useState<BackgroundJob | null>(initial);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);

  async function act(action: () => Promise<void>) {
    setBusy(true);
    setMessage(null);
    try {
      await action();
    } finally {
      setBusy(false);
    }
  }

  const queue = () =>
    act(async () => {
      const result = await queueJobAction(slug, code);
      if (!result.ok) return setMessage({ tone: "error", text: result.message });
      setJob(result.data);
      setMessage({ tone: "success", text: "The background job is queued." });
    });

  const run = () =>
    act(async () => {
      const result = await runJobAction(slug, code);
      if (!result.ok) return setMessage({ tone: "error", text: result.message });
      setJob(result.data.job);
      setMessage(
        result.data.started
          ? { tone: "success", text: "The background job started." }
          : { tone: "warn", text: runReasonLabel(result.data.reason) },
      );
    });

  const cancel = () =>
    act(async () => {
      const result = await cancelJobAction(slug, code);
      if (!result.ok) return setMessage({ tone: "error", text: result.message });
      setMessage(
        result.data.cancelled
          ? { tone: "success", text: "The queued job was cancelled." }
          : { tone: "warn", text: "Nothing was cancelled. The job is no longer queued." },
      );
      const refreshed = await refreshJobAction(slug, code);
      if (refreshed.ok) setJob(refreshed.data);
    });

  return (
    <section aria-label="Background job">
      <Alert tone="info">{SIMULATED_NOTE}</Alert>
      {job ? (
        <p>
          Latest job: <strong>{jobStatusLabel(job.status)}</strong>
        </p>
      ) : (
        <p>This request has no background job yet.</p>
      )}
      <p>
        {canQueue(job) ? (
          <button type="button" className="btn primary" onClick={queue} disabled={busy}>
            Queue a background job
          </button>
        ) : null}{" "}
        {canRun(job) ? (
          <button type="button" className="btn" onClick={run} disabled={busy}>
            Run the queued job
          </button>
        ) : null}{" "}
        {canCancel(job) ? (
          <button type="button" className="btn" onClick={cancel} disabled={busy}>
            Cancel the queued job
          </button>
        ) : null}
      </p>
      {message ? <Alert tone={message.tone}>{message.text}</Alert> : null}
      {job && job.attempts.length > 0 ? (
        <TableWrap caption="Attempts of the latest background job">
          <thead>
            <tr>
              <th scope="col">Attempt</th>
              <th scope="col">Status</th>
              <th scope="col">Ended because</th>
              <th scope="col">Started</th>
              <th scope="col">Ended</th>
            </tr>
          </thead>
          <tbody>
            {job.attempts.map((attempt) => (
              <tr key={attempt.attempt_no}>
                <td>{attempt.attempt_no}</td>
                <td>{attempt.status}</td>
                <td>{attempt.end_reason ?? "Not ended"}</td>
                <td>{attempt.started_at}</td>
                <td>{attempt.ended_at ?? "Not ended"}</td>
              </tr>
            ))}
          </tbody>
        </TableWrap>
      ) : null}
    </section>
  );
}
