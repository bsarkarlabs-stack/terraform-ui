"use client";

// Approve or reject one saved plan (G04). The buttons call server actions; the API decides. One Idempotency-Key is kept
// for an approve attempt that failed without an answer, so a retry cannot approve twice.
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { approvePlanAction, rejectPlanAction } from "@/app/requests/[id]/plan/actions";
import { newIdempotencyKey } from "./idempotency-key";
import { reasonError, REASON_MAX } from "@/lib/plan-review";

export function PlanDecision({
  slug,
  code,
  planId,
  canApprove,
  canReject,
}: {
  slug: string;
  code: string;
  planId: string;
  canApprove: boolean;
  canReject: boolean;
}) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [reasonProblem, setReasonProblem] = useState<string | null>(null);
  const attemptKey = useRef<string | null>(null);

  if (!canApprove && !canReject) {
    return <p className="hint">Only a project approver can approve or reject this plan. Your role can only view it.</p>;
  }

  async function approve() {
    if (pending) return;
    setPending(true);
    setMessage(null);
    attemptKey.current ??= newIdempotencyKey();
    try {
      const result = await approvePlanAction({ slug, code, planId, idempotencyKey: attemptKey.current });
      setMessage(result.message);
      if (result.ok) {
        attemptKey.current = null;
        router.refresh();
      }
    } catch {
      // No answer is known, so the key is kept: a retry with it cannot approve twice.
      setMessage("The decision could not be recorded. Try again in a moment.");
    } finally {
      setPending(false);
    }
  }

  async function reject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const problem = reasonError(reason);
    setReasonProblem(problem);
    if (problem) return;
    setPending(true);
    setMessage(null);
    try {
      const result = await rejectPlanAction({ slug, code, planId, reason });
      setMessage(result.message);
      if (result.ok) {
        setReason("");
        router.refresh();
      }
    } catch {
      setMessage("The decision could not be recorded. Try again in a moment.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="plan-decision-title" className="panel">
      <h3 id="plan-decision-title">Decision</h3>
      {canApprove && (
        <p>
          <button className="btn primary" type="button" onClick={approve} aria-disabled={pending}>
            {pending ? "Recording…" : "Approve plan"}
          </button>
        </p>
      )}
      {canReject && (
        <form onSubmit={reject} noValidate aria-label="Reject plan">
          <div className="field">
            <label htmlFor="plan-reject-reason">Reason for rejecting</label>
            <textarea
              id="plan-reject-reason"
              value={reason}
              maxLength={REASON_MAX + 1}
              onChange={(e) => {
                setReason(e.target.value);
                if (reasonProblem) setReasonProblem(null);
              }}
              aria-invalid={reasonProblem ? true : undefined}
              aria-describedby={reasonProblem ? "plan-reject-reason-error" : undefined}
              readOnly={pending}
            />
            {reasonProblem && (
              <div className="error" id="plan-reject-reason-error">
                {reasonProblem}
              </div>
            )}
          </div>
          <p>
            <button className="btn" type="submit" aria-disabled={pending}>
              {pending ? "Recording…" : "Reject plan"}
            </button>
          </p>
        </form>
      )}
      {message && (
        <p role="status" className="hint">
          {message}
        </p>
      )}
    </section>
  );
}
