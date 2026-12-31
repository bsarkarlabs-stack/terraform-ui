"use client";

import { useState, type FormEvent } from "react";
import { checkEc2PilotAction, type Ec2PilotActionResult } from "./actions";
import { DEFAULT_EC2_PILOT_FORM, errorLines, type Ec2PilotForm as FormValues } from "@/lib/ec2-pilot";

// Native inputs with labels, so the form works by keyboard and screen reader. The API checks every value again.
export function Ec2PilotForm({ slug }: { slug: string }) {
  const [form, setForm] = useState<FormValues>(DEFAULT_EC2_PILOT_FORM);
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<Ec2PilotActionResult | null>(null);

  function set<K extends keyof FormValues>(key: K, value: FormValues[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    try {
      setResult(await checkEc2PilotAction({ slug, form }));
    } catch {
      setResult({ ok: false, message: "The eligibility check could not be run. Try again in a moment." });
    } finally {
      setPending(false);
    }
  }

  const text = (id: string, label: string, key: "stackSourceDir" | "region" | "subnetCidr" | "availabilityZone" | "imageArchitecture" | "stateKey") => (
    <p>
      <label htmlFor={id}>{label}</label>{" "}
      <input id={id} name={id} type="text" value={form[key]} onChange={(e) => set(key, e.target.value)} />
    </p>
  );

  return (
    <>
      <form onSubmit={onSubmit} aria-label="EC2 pilot eligibility">
        {text("stack-dir", "Stack directory", "stackSourceDir")}
        {text("region", "Region", "region")}
        {text("subnet-cidr", "Subnet CIDR (inside the synthetic VPC 10.20.0.0/16)", "subnetCidr")}
        {text("az", "Availability zone", "availabilityZone")}
        {text("arch", "Image architecture (x86_64 or arm64)", "imageArchitecture")}
        {text("state-key", "Backend state key (must be new)", "stateKey")}
        <fieldset>
          <legend>Options</legend>
          <label>
            <input type="checkbox" checked={form.rootEncrypted} onChange={(e) => set("rootEncrypted", e.target.checked)} />{" "}
            Encrypted root volume
          </label>
          <br />
          <label>
            <input type="checkbox" checked={form.sharedGroup} onChange={(e) => set("sharedGroup", e.target.checked)} />{" "}
            Use a shared security group
          </label>
          <br />
          <label>
            <input type="checkbox" checked={form.wildcardIam} onChange={(e) => set("wildcardIam", e.target.checked)} />{" "}
            Instance profile grants wildcard actions
          </label>
        </fieldset>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Checking..." : "Check eligibility"}
        </button>
      </form>

      {result && !result.ok && (
        <p role="alert" className="alert warn">
          {result.message}
        </p>
      )}
      {result && result.ok && (
        <section aria-live="polite">
          <h2>{result.data.ok ? "Eligible for a Cursor patch (simulated)" : "Not eligible"}</h2>
          <p>Simulated result. Read-only. Next action: {result.data.next_action === "cursor_patch" ? "Cursor patch" : "stop"}.</p>
          {errorLines(result.data.errors).length > 0 && (
            <ul>
              {errorLines(result.data.errors).map((line) => (
                <li key={line.label}>
                  <strong>{line.label}:</strong> {line.message}
                </li>
              ))}
            </ul>
          )}
          <p className="hint">Steps passed: {result.data.steps_passed.join(", ") || "none"}</p>
        </section>
      )}
    </>
  );
}
