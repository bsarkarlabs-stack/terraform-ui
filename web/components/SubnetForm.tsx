"use client";

// The subnet form (C9-1). Each change is checked by the platform API through a server action. The tfvars preview
// is shown only when the API says the values are valid. After a review step the request is created by the API,
// which checks the values again. The page gives this form a key per target, so a target change drops every choice.
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { checkSubnetAction, submitSubnetAction, type SubnetCheck } from "@/app/catalog/subnet/actions";
import { fieldA11y } from "../lib/field-a11y";
import { ReviewSummary } from "@/components/ReviewSummary";
import { useReviewedSubmit } from "@/components/use-reviewed-submit";
import { summaryError } from "@/lib/network-submit";
import { buildSubnetTfvars, SUBNET_MAIN_TF_PREVIEW } from "@/lib/subnet-hcl";
import { planSubnetPilotAction, type PilotAnswer } from "./subnet-pilot/actions";
import { isSingleSubnetAddition, pilotReviewRow } from "./subnet-pilot/subnet-pilot-plan";
import type { VpcOut } from "@/lib/api/subnets";
import type { TargetOut } from "@/lib/api/types";

type Props = {
  slug: string;
  target: TargetOut;
  vpcs: VpcOut[];
};

export function SubnetForm({ slug, target, vpcs }: Props) {
  const first = vpcs[0];
  const [vpcId, setVpcId] = useState(first?.id ?? "");
  const [subnetName, setSubnetName] = useState("pt-test-private-a");
  const [cidr, setCidr] = useState(first?.cidr ? suggestCidr(first.cidr) : "");
  const [az, setAz] = useState(first?.azs[0] ?? "");
  const [routeTableId, setRouteTableId] = useState(first?.route_tables[0] ?? "");
  // The last answer is kept with the values it was made for. When the values change, it no longer applies and is
  // not shown, so an old "valid" result or tfvars preview cannot stay on screen for new values.
  const [answer, setAnswer] = useState<{ key: string; result: SubnetCheck } | null>(null);

  const vpc = vpcs.find((v) => v.id === vpcId);
  const values = useMemo(
    () => ({ target_key: target.key, vpc_id: vpcId, subnet_name: subnetName, cidr, az, route_table_id: routeTableId }),
    [target.key, vpcId, subnetName, cidr, az, routeTableId],
  );
  const valuesKey = JSON.stringify(values);
  const [summary, setSummary] = useState("");
  const [tried, setTried] = useState(false);
  const request = useReviewedSubmit(JSON.stringify([values, summary]));
  const reviewButton = useRef<HTMLButtonElement>(null);
  const check = answer?.key === valuesKey ? answer.result : null;
  // The planned change (H01) is asked for once the review opens on accepted values. It is kept with its values, like the check.
  const [pilot, setPilot] = useState<{ key: string; answer: PilotAnswer } | null>(null);
  const plannedValid = check?.status === "valid";
  useEffect(() => {
    if (!request.reviewing || !plannedValid) return;
    let current = true;
    const key = JSON.stringify(values);
    planSubnetPilotAction(slug, values).then(
      (answer) => current && setPilot({ key, answer }),
      () => current && setPilot({ key, answer: { status: "unavailable" } }),
    );
    return () => {
      current = false;
    };
  }, [request.reviewing, plannedValid, slug, values]);
  const planned = pilot?.key === valuesKey ? pilot.answer : null;

  // Ask the API on every change. A stale answer is ignored, so only the latest check is shown.
  useEffect(() => {
    let current = true;
    const key = JSON.stringify(values);
    const record = (result: SubnetCheck) => {
      if (current) setAnswer({ key, result });
    };
    checkSubnetAction(slug, values).then(record, () =>
      record({ status: "unavailable", message: "The check could not be done. Try again in a moment." }),
    );
    return () => {
      current = false;
    };
  }, [slug, values]);

  // A new target has its own VPCs. Reset the VPC-dependent choices when the target changes.
  function chooseVpc(next: string) {
    const found = vpcs.find((v) => v.id === next);
    setVpcId(next);
    setAz(found?.azs[0] ?? "");
    setRouteTableId(found?.route_tables[0] ?? "");
    setCidr(found ? suggestCidr(found.cidr) : "");
  }

  const errors: Record<string, string> = { ...(check?.status === "invalid" ? check.errors : {}), ...request.fields };
  const valid = check?.status === "valid";
  const summaryProblem = tried ? (summaryError(summary) ?? errors.summary) : errors.summary;
  const tfvars = valid
    ? buildSubnetTfvars({ vpcId, subnetName, cidr, az, routeTableId }, target.region_label)
    : null;
  const vpcField = useRef<HTMLSelectElement>(null);

  // After "Show VPCs" the page reloads and focus would sit on body (F7). Land on the VPC field.
  useEffect(() => {
    vpcField.current?.focus();
  }, [target.key]);

  // A refused submit stays on this form. Move focus to the first field that failed.
  useEffect(() => {
    if (!request.message) return;
    const firstError = document.querySelector<HTMLElement>("#subnet-form .error");
    const fieldId = firstError?.id.replace(/-error$/, "");
    const field = fieldId ? document.getElementById(fieldId) : null;
    (field ?? reviewButton.current)?.focus();
  }, [request.message]);

  function onReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTried(true);
    if (valid && !summaryError(summary)) request.review();
  }

  function onBack() {
    request.close();
    reviewButton.current?.focus();
  }

  return (
    <>
      <div className="panel">
        {vpcs.length === 0 ? (
          <div className="notice">No VPC is registered for this target, so a subnet cannot be checked here.</div>
        ) : (
          <form id="subnet-form" className="form-grid" aria-label="Subnet request" onSubmit={onReview} noValidate>
            <div className="field">
              <label htmlFor="vpc">VPC</label>
              <select
                id="vpc"
                ref={vpcField}
                value={vpcId}
                {...fieldA11y("vpc", errors.vpc_id)}
                onChange={(e) => chooseVpc(e.target.value)}
              >
                {vpcs.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} ({v.cidr})
                  </option>
                ))}
              </select>
              {errors.vpc_id && <div id="vpc-error" className="error">{errors.vpc_id}</div>}
            </div>

            <div className="field">
              <label htmlFor="name">Subnet name</label>
              <input id="name" value={subnetName} {...fieldA11y("name", errors.subnet_name)} onChange={(e) => setSubnetName(e.target.value)} />
              {errors.subnet_name && <div id="name-error" className="error">{errors.subnet_name}</div>}
            </div>

            <div className="field">
              <label htmlFor="cidr">CIDR block</label>
              <input id="cidr" value={cidr} {...fieldA11y("cidr", errors.cidr, "cidr-hint")} onChange={(e) => setCidr(e.target.value)} />
              <div id="cidr-hint" className="hint">Between /16 and /28, inside the VPC range, no overlap with existing subnets.</div>
              {errors.cidr && <div id="cidr-error" className="error">{errors.cidr}</div>}
            </div>

            <div className="field">
              <label htmlFor="az">Availability zone</label>
              <select id="az" value={az} {...fieldA11y("az", errors.az)} onChange={(e) => setAz(e.target.value)}>
                {(vpc?.azs ?? []).map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </select>
              {errors.az && <div id="az-error" className="error">{errors.az}</div>}
            </div>

            <div className="field">
              <label htmlFor="rt">Route table</label>
              <select id="rt" value={routeTableId} {...fieldA11y("rt", errors.route_table_id)} onChange={(e) => setRouteTableId(e.target.value)}>
                {(vpc?.route_tables ?? []).map((rt) => (
                  <option key={rt} value={rt}>
                    {rt}
                  </option>
                ))}
              </select>
              {errors.route_table_id && <div id="rt-error" className="error">{errors.route_table_id}</div>}
            </div>

            <div className="field">
              <label htmlFor="summary">Summary (required)</label>
              <input
                id="summary"
                value={summary}
                maxLength={200}
                {...fieldA11y("summary", summaryProblem)}
                onChange={(e) => setSummary(e.target.value)}
              />
              {summaryProblem && (
                <div id="summary-error" className="error">
                  {summaryProblem}
                </div>
              )}
            </div>

            <div>
              <button className="btn primary" type="submit" ref={reviewButton}>
                Review request
              </button>
              <span className="hint" role="status" style={{ marginLeft: 12 }}>
                {valid ? "The platform accepts these values." : check?.status === "invalid" ? "Fix the fields above." : "Checking…"}
              </span>
            </div>
          </form>
        )}

        {check?.status === "unavailable" && <div className="notice warn" role="alert">{check.message}</div>}
        {request.message && <div className="notice warn" role="alert">{request.message}</div>}
      </div>

      {request.reviewing && valid && (
        <ReviewSummary
          rows={[
            { label: "Target", value: `${target.label} (${target.environment})` },
            { label: "VPC", value: vpc ? `${vpc.name} (${vpc.id}, ${vpc.cidr})` : vpcId },
            { label: "Subnet name", value: subnetName },
            { label: "CIDR block", value: cidr },
            { label: "Availability zone", value: az },
            { label: "Route table", value: routeTableId },
            { label: "Summary", value: summary.trim() },
            ...(planned?.status === "planned" && isSingleSubnetAddition(planned.plan) ? [pilotReviewRow(planned.plan)] : []),
          ]}
          pending={request.pending}
          onBack={onBack}
          onSubmit={() => request.submit((key) => submitSubnetAction(slug, values, summary, key))}
        />
      )}

      <h2>Preview: terraform.tfvars</h2>
      {tfvars ? (
        <pre tabIndex={0} role="region" aria-label="terraform.tfvars preview">
          {tfvars}
        </pre>
      ) : (
        <div className="notice">The preview appears when the platform accepts the values.</div>
      )}

      <h2>Preview: main.tf (fixed stack template)</h2>
      <p className="subtitle">Every subnet request uses this same stack. Only the tfvars file changes.</p>
      <pre tabIndex={0} role="region" aria-label="main.tf template preview">
        {SUBNET_MAIN_TF_PREVIEW}
      </pre>
    </>
  );
}

// A starting CIDR inside the VPC: the first /24 of its range, if the VPC is a /16. Otherwise the VPC range itself.
function suggestCidr(vpcCidr: string): string {
  const match = /^(\d+)\.(\d+)\.\d+\.\d+\/(\d+)$/.exec(vpcCidr);
  if (!match || Number(match[3]) > 24) return vpcCidr;
  return `${match[1]}.${match[2]}.3.0/24`;
}
