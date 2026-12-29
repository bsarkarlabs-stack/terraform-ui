"use client";

// The subnet form (C9-1). Each change is checked by the platform API through a server action. The tfvars preview
// is shown only when the API says the values are valid. Nothing is created here; a change request is made from
// the New change page.
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { checkSubnetAction, type SubnetCheck } from "@/app/catalog/subnet/actions";
import { buildSubnetTfvars, SUBNET_MAIN_TF_PREVIEW } from "@/lib/subnet-hcl";
import type { VpcOut } from "@/lib/api/subnets";
import type { TargetOut } from "@/lib/api/types";

type Props = {
  slug: string;
  targets: TargetOut[];
  target: TargetOut;
  vpcs: VpcOut[];
};

export function SubnetForm({ slug, targets, target, vpcs }: Props) {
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
  const check = answer?.key === valuesKey ? answer.result : null;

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

  const errors = check?.status === "invalid" ? check.errors : {};
  const valid = check?.status === "valid";
  const tfvars = valid
    ? buildSubnetTfvars({ vpcId, subnetName, cidr, az, routeTableId }, target.region_label)
    : null;
  const enc = encodeURIComponent(slug);

  return (
    <>
      <div className="panel">
        <form method="get" action="/catalog/subnet" aria-label="Choose target" style={{ marginBottom: 16 }}>
          <input type="hidden" name="project" value={slug} />
          <div className="field" style={{ maxWidth: 360 }}>
            <label htmlFor="target">Target</label>
            <select id="target" name="target" defaultValue={target.key}>
              {targets.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.label} ({t.environment})
                </option>
              ))}
            </select>
          </div>
          <p>
            <button className="btn secondary" type="submit">
              Show VPCs for this target
            </button>
          </p>
        </form>

        {vpcs.length === 0 ? (
          <div className="notice">No VPC is registered for this target, so a subnet cannot be checked here.</div>
        ) : (
          <div className="form-grid">
            <div className="field">
              <label htmlFor="vpc">VPC</label>
              <select id="vpc" value={vpcId} aria-invalid={errors.vpc_id ? true : undefined} onChange={(e) => chooseVpc(e.target.value)}>
                {vpcs.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} ({v.cidr})
                  </option>
                ))}
              </select>
              {errors.vpc_id && <div className="error">{errors.vpc_id}</div>}
            </div>

            <div className="field">
              <label htmlFor="name">Subnet name</label>
              <input id="name" value={subnetName} aria-invalid={errors.subnet_name ? true : undefined} onChange={(e) => setSubnetName(e.target.value)} />
              {errors.subnet_name && <div className="error">{errors.subnet_name}</div>}
            </div>

            <div className="field">
              <label htmlFor="cidr">CIDR block</label>
              <input id="cidr" value={cidr} aria-invalid={errors.cidr ? true : undefined} onChange={(e) => setCidr(e.target.value)} />
              <div className="hint">Between /16 and /28, inside the VPC range, no overlap with existing subnets.</div>
              {errors.cidr && <div className="error">{errors.cidr}</div>}
            </div>

            <div className="field">
              <label htmlFor="az">Availability zone</label>
              <select id="az" value={az} aria-invalid={errors.az ? true : undefined} onChange={(e) => setAz(e.target.value)}>
                {(vpc?.azs ?? []).map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </select>
              {errors.az && <div className="error">{errors.az}</div>}
            </div>

            <div className="field">
              <label htmlFor="rt">Route table</label>
              <select id="rt" value={routeTableId} aria-invalid={errors.route_table_id ? true : undefined} onChange={(e) => setRouteTableId(e.target.value)}>
                {(vpc?.route_tables ?? []).map((rt) => (
                  <option key={rt} value={rt}>
                    {rt}
                  </option>
                ))}
              </select>
              {errors.route_table_id && <div className="error">{errors.route_table_id}</div>}
            </div>
          </div>
        )}

        {check?.status === "unavailable" && <div className="notice warn" role="alert">{check.message}</div>}

        <div style={{ marginTop: 16 }}>
          <Link className="btn primary" href={`/requests/new?project=${enc}&target=${encodeURIComponent(target.key)}&type=aws_subnet`}>
            Continue to a change request
          </Link>
          <span className="hint" style={{ marginLeft: 12 }}>
            {valid ? "The platform accepts these values." : check?.status === "invalid" ? "Fix the fields above." : "Checking…"}
          </span>
        </div>
      </div>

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
