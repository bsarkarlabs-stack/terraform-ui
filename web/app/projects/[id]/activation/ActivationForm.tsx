"use client";

import { useState, type FormEvent } from "react";
import { activateTargetsAction } from "./actions";
import { Notice, useSubmit } from "@/components/FormState";
import { canActivateKeys } from "@/lib/project-activation";

// Native checkboxes in a fieldset, so the form works by keyboard and screen reader. The API checks the role, the
// reviewed digest and each target again. A fixture target is never offered here, and the API refuses it anyway.
export function ActivationForm({
  slug,
  digest,
  eligible,
  initiallyActive,
}: {
  slug: string;
  digest: string;
  eligible: string[];
  initiallyActive: string[];
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const [active, setActive] = useState<string[]>(initiallyActive);
  const { pending, message, success, run } = useSubmit();
  const ready = canActivateKeys(eligible, selected);

  function toggle(key: string, checked: boolean) {
    setSelected((current) => (checked ? [...current.filter((item) => item !== key), key] : current.filter((item) => item !== key)));
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(async () => {
      const result = await activateTargetsAction({ slug, digest, targetKeys: selected });
      if (!result.ok) return result;
      setActive(result.data.activated_target_keys);
      setSelected([]);
      return { ok: true };
    }, "Targets activated under this routing.");
  }

  if (eligible.length === 0) {
    return <p className="hint">No target is routable yet. Fix the reasons in the routing preview, then review it again.</p>;
  }

  return (
    <section aria-labelledby="activate-heading">
      <h2 id="activate-heading">Activate live targets</h2>
      <p className="hint">Only routable targets can be selected. A fixture or simulated target is never offered.</p>
      <form aria-label="Activate targets" onSubmit={onSubmit} noValidate>
        <fieldset>
          <legend>Routable targets</legend>
          {eligible.map((key) => (
            <div className="field" key={key}>
              <label>
                <input
                  type="checkbox"
                  name="target"
                  value={key}
                  checked={selected.includes(key)}
                  onChange={(event) => toggle(key, event.target.checked)}
                />{" "}
                {key}
                {active.includes(key) ? " (activated)" : ""}
              </label>
            </div>
          ))}
        </fieldset>
        <p>
          <button className="btn primary" type="submit" disabled={pending || !ready}>
            {pending ? "Activating…" : "Activate selected targets"}
          </button>
        </p>
        <Notice message={message} success={success} />
      </form>
    </section>
  );
}
