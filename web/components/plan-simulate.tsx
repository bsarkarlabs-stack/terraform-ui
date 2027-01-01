"use client";

// Runs the simulated plan for a request with no saved plan yet (G04). The server action checks the flag and the API
// checks the role and the request. Nothing is applied. A refused or failed run is shown as not made, never as a rejection.
import { useRouter } from "next/navigation";
import { useState } from "react";
import { simulatePlanAction } from "@/app/requests/[id]/plan/actions";
import { SIMULATE_UNAVAILABLE } from "@/lib/plan-review";

export function SimulatePlanButton({ slug, code }: { slug: string; code: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function run() {
    if (pending) return;
    setPending(true);
    setMessage(null);
    try {
      const result = await simulatePlanAction({ slug, code });
      setMessage(result.message);
      if (result.ok) router.refresh();
    } catch {
      setMessage(SIMULATE_UNAVAILABLE);
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="simulate-plan-title" className="panel">
      <h3 id="simulate-plan-title">Simulated plan</h3>
      <p className="hint">Makes a simulated plan of the newest commit. Nothing is applied and no Terraform runs.</p>
      <button className="btn primary" type="button" onClick={run} aria-disabled={pending}>
        {pending ? "Making the plan..." : "Make simulated plan"}
      </button>
      <p role="status" className="hint">
        {message}
      </p>
    </section>
  );
}
