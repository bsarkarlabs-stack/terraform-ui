"use client";

// Withdraw one change request (D-043). Two steps: the user asks, then confirms. The server action calls the API, which
// decides. The history stays; the request ends in Rejected.
import { useRouter } from "next/navigation";
import { useState } from "react";
import { withdrawRequestAction } from "@/app/requests/[id]/withdraw-actions";
import { WITHDRAW_REASON_MAX } from "@/lib/withdraw";

export function WithdrawRequest({ slug, code, claimed }: { slug: string; code: string; claimed: boolean }) {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function confirm() {
    if (pending) return;
    setPending(true);
    setMessage(null);
    const result = await withdrawRequestAction({ slug, code, reason: reason });
    setPending(false);
    setMessage(result.message);
    if (result.ok) {
      setDone(true);
      setConfirming(false);
      router.refresh();
    }
  }

  if (done) {
    return (
      <p role="status" data-testid="withdraw-result">
        {message}
      </p>
    );
  }

  if (!confirming) {
    return (
      <div>
        <p className="hint">You can withdraw this request while it has not been approved. Its history is kept.</p>
        <button type="button" className="btn" onClick={() => setConfirming(true)}>
          Withdraw request
        </button>
        {message && <p role="alert">{message}</p>}
      </div>
    );
  }

  return (
    <div>
      <p>Withdraw this request? Its workspace is discarded. The history stays, and the request ends as Rejected.</p>
      {claimed && (
        <p className="hint">An agent holds this request. Withdrawing closes its claim, so the agent cannot submit after that.</p>
      )}
      <label>
        Reason (optional)
        <textarea
          value={reason}
          maxLength={WITHDRAW_REASON_MAX}
          onChange={(e) => setReason(e.target.value)}
          rows={3}
        />
      </label>
      <p className="hint">
        {reason.length} of {WITHDRAW_REASON_MAX} characters
      </p>
      <div>
        <button type="button" className="btn danger" onClick={confirm} disabled={pending}>
          {pending ? "Withdrawing…" : "Yes, withdraw"}
        </button>{" "}
        <button type="button" className="btn" onClick={() => setConfirming(false)} disabled={pending}>
          Keep request
        </button>
      </div>
      {message && <p role="alert">{message}</p>}
    </div>
  );
}
