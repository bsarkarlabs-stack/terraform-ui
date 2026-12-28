"use client";

import { useState } from "react";
import { MockSubnetInput, targets, vpcs } from "@/lib/mock-data";
import { validateSubnet } from "@/lib/subnet-validation";
import { buildSubnetTfvars, SUBNET_MAIN_TF } from "@/lib/subnet-hcl";

const initial: MockSubnetInput = {
  vpcId: "vpc-mock-01",
  subnetName: "pt-test-private-a",
  cidr: "10.10.3.0/24",
  az: "mock-az-a",
  routeTableId: "rtb-mock-private",
};

export default function SubnetFormPage() {
  const [targetId, setTargetId] = useState(targets[0].id);
  const [values, setValues] = useState<MockSubnetInput>(initial);

  const target = targets.find((t) => t.id === targetId) ?? targets[0];
  const availableVpcs = vpcs.filter((v) => v.targetId === target.id);
  const vpc = availableVpcs.find((v) => v.id === values.vpcId);
  const errors = validateSubnet(values, vpc);
  const valid = Object.keys(errors).length === 0;
  const tfvars = valid ? buildSubnetTfvars(values, target.region) : null;

  function update<K extends keyof MockSubnetInput>(key: K, value: MockSubnetInput[K]) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  // A new target has its own VPCs, AZs and route tables. Keep the old choices only if they still exist there.
  function chooseTarget(nextId: string) {
    const nextVpcs = vpcs.filter((v) => v.targetId === nextId);
    const first = nextVpcs[0];
    setTargetId(nextId);
    setValues((prev) => ({
      ...prev,
      vpcId: first?.id ?? "",
      az: first?.azs[0] ?? "",
      routeTableId: first?.routeTables[0] ?? "",
    }));
  }

  return (
    <>
      <h1>
        Private subnet in existing VPC <span className="tag mock">Mock data</span>
      </h1>
      <p className="subtitle">Fill in the form. The page checks the values and previews the Terraform files. Nothing is created.</p>

      <div className="notice warn">
        Request creation is not connected yet (phase M2). The button below is disabled on purpose, so this page cannot pretend to deploy.
      </div>

      <div className="panel">
        <div className="form-grid">
          <div className="field">
            <label htmlFor="target">Target</label>
            <select id="target" value={targetId} onChange={(e) => chooseTarget(e.target.value)}>
              {targets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>
            <div className="hint">Account and region come from the project registry, not from this form.</div>
          </div>

          <div className="field">
            <label htmlFor="vpc">VPC</label>
            <select id="vpc" value={values.vpcId} aria-invalid={errors.vpcId ? true : undefined} onChange={(e) => update("vpcId", e.target.value)}>
              {availableVpcs.length === 0 && <option value="">No VPCs for this target</option>}
              {availableVpcs.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} ({v.cidr})
                </option>
              ))}
            </select>
            {errors.vpcId && <div className="error">{errors.vpcId}</div>}
          </div>

          <div className="field">
            <label htmlFor="name">Subnet name</label>
            <input id="name" value={values.subnetName} aria-invalid={errors.subnetName ? true : undefined} onChange={(e) => update("subnetName", e.target.value)} />
            {errors.subnetName && <div className="error">{errors.subnetName}</div>}
          </div>

          <div className="field">
            <label htmlFor="cidr">CIDR block</label>
            <input id="cidr" value={values.cidr} aria-invalid={errors.cidr ? true : undefined} onChange={(e) => update("cidr", e.target.value)} />
            <div className="hint">Between /16 and /28, inside the VPC range, no overlap with existing subnets.</div>
            {errors.cidr && <div className="error">{errors.cidr}</div>}
          </div>

          <div className="field">
            <label htmlFor="az">Availability zone</label>
            <select id="az" value={values.az} aria-invalid={errors.az ? true : undefined} onChange={(e) => update("az", e.target.value)}>
              {(vpc?.azs ?? []).map((az) => (
                <option key={az} value={az}>
                  {az}
                </option>
              ))}
            </select>
            {errors.az && <div className="error">{errors.az}</div>}
          </div>

          <div className="field">
            <label htmlFor="rt">Route table</label>
            <select id="rt" value={values.routeTableId} aria-invalid={errors.routeTableId ? true : undefined} onChange={(e) => update("routeTableId", e.target.value)}>
              {(vpc?.routeTables ?? []).map((rt) => (
                <option key={rt} value={rt}>
                  {rt}
                </option>
              ))}
            </select>
            {errors.routeTableId && <div className="error">{errors.routeTableId}</div>}
          </div>
        </div>

        <div style={{ marginTop: 16 }}>
          <span className="button-disabled" aria-disabled="true">
            Create request (not connected yet)
          </span>
          <span className="hint" style={{ marginLeft: 12 }}>
            {valid ? "Input is valid for the mock VPC." : "Fix the fields above to see the preview."}
          </span>
        </div>
      </div>

      <h2>Preview: terraform.tfvars</h2>
      {tfvars ? (
        <pre tabIndex={0} role="region" aria-label="terraform.tfvars preview">
          {tfvars}
        </pre>
      ) : (
        <div className="notice">Preview appears when all fields are valid.</div>
      )}

      <h2>Preview: main.tf (fixed stack template)</h2>
      <p className="subtitle">Every subnet request uses this same stack. Only the tfvars file changes.</p>
      <pre tabIndex={0} role="region" aria-label="main.tf template preview">
        {SUBNET_MAIN_TF}
      </pre>
    </>
  );
}
