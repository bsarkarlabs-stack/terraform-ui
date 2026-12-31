"use client";

// The security-group form (A02): one group with one rule. The API checks the values (broad ingress is denied) before
// the review step and again when the request is created. The page keys this form by target.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { checkSecurityGroupAction, submitSecurityGroupAction } from "@/app/catalog/security-group/actions";
import { fieldA11y } from "../lib/field-a11y";
import { ReviewSummary } from "@/components/ReviewSummary";
import { useReviewedSubmit } from "@/components/use-reviewed-submit";
import type { SecurityGroupIn } from "@/lib/api/security-groups";
import type { VpcOut } from "@/lib/api/subnets";
import type { TargetOut } from "@/lib/api/types";
import { summaryError } from "@/lib/network-submit";
import { securityGroupBody, type SecurityGroupDraft } from "@/lib/security-group-form";

export type VpcWithGroups = VpcOut & { groups: string[] };

export function SecurityGroupForm({ slug, target, vpcs }: { slug: string; target: TargetOut; vpcs: VpcWithGroups[] }) {
  const [draft, setDraft] = useState<SecurityGroupDraft>({
    vpcId: vpcs[0]?.id ?? "",
    groupName: "",
    direction: "ingress",
    protocol: "tcp",
    fromPort: "",
    toPort: "",
    source: "cidr",
    cidr: "",
    groupId: "",
    consumers: "",
  });
  const [summary, setSummary] = useState("");
  const [checked, setChecked] = useState<{ key: string; errors: Record<string, string>; message: string | null } | null>(
    null,
  );
  const [checking, setChecking] = useState(false);
  const body: SecurityGroupIn = securityGroupBody(target.key, draft);
  const key = JSON.stringify([body, summary]);
  const request = useReviewedSubmit(key);
  const reviewButton = useRef<HTMLButtonElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const vpc = vpcs.find((v) => v.id === draft.vpcId);
  const current = checked?.key === key ? checked : null;
  const errors: Record<string, string> = { ...(current?.errors ?? {}), ...request.fields };
  const ports = draft.protocol === "tcp" || draft.protocol === "udp";

  // A check that refuses a value moves focus to the first field that failed (A02 keyboard navigation).
  useEffect(() => {
    if (!checked || Object.keys(checked.errors).length === 0) return;
    formRef.current?.querySelector<HTMLElement>("[aria-invalid='true']")?.focus();
  }, [checked]);

  function set(change: Partial<SecurityGroupDraft>) {
    setDraft((value) => ({ ...value, ...change }));
  }

  async function onReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (checking) return;
    const problem = summaryError(summary);
    setChecking(true);
    try {
      const result = await checkSecurityGroupAction(slug, body);
      const found = result.status === "invalid" ? result.errors : {};
      setChecked({
        key,
        errors: problem ? { ...found, summary: problem } : found,
        message: result.status === "unavailable" ? result.message : null,
      });
      if (result.status === "valid" && !problem) request.review();
    } catch {
      setChecked({ key, errors: {}, message: "The check could not be done. Try again in a moment." });
    } finally {
      setChecking(false);
    }
  }

  if (vpcs.length === 0) {
    return <div className="notice">No VPC is known for this target, so a security group cannot be requested here.</div>;
  }

  const text = (id: string, label: string, value: string, field: string, change: (next: string) => void) => (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={value}
        maxLength={id === "sg-name" ? 63 : undefined}
        {...fieldA11y(id, errors[field])}
        onChange={(e) => change(e.target.value)}
      />
      {errors[field] && (
        <div id={`${id}-error`} className="error">
          {errors[field]}
        </div>
      )}
    </div>
  );

  return (
    <>
      <div className="panel">
        <form ref={formRef} className="form-grid" aria-label="Security group request" onSubmit={onReview} noValidate>
          <div className="field">
            <label htmlFor="sg-vpc">VPC</label>
            {/* A group belongs to its VPC, so a VPC change clears the chosen source group. */}
            <select
              id="sg-vpc"
              autoFocus
              value={draft.vpcId}
              {...fieldA11y("sg-vpc", errors.vpc_id)}
              onChange={(e) => set({ vpcId: e.target.value, groupId: "" })}
            >
              {vpcs.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} ({v.cidr})
                </option>
              ))}
            </select>
            {errors.vpc_id && <div id="sg-vpc-error" className="error">{errors.vpc_id}</div>}
          </div>
          {text("sg-name", "Group name", draft.groupName, "group_name", (groupName) => set({ groupName }))}
          <div className="field">
            <label htmlFor="sg-direction">Direction</label>
            <select
              id="sg-direction"
              value={draft.direction}
              onChange={(e) => set({ direction: e.target.value as SecurityGroupDraft["direction"] })}
            >
              <option value="ingress">Ingress (inbound)</option>
              <option value="egress">Egress (outbound)</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="sg-protocol">Protocol</label>
            <select
              id="sg-protocol"
              value={draft.protocol}
              {...fieldA11y("sg-protocol", errors.protocol)}
              onChange={(e) => set({ protocol: e.target.value as SecurityGroupDraft["protocol"] })}
            >
              <option value="tcp">tcp</option>
              <option value="udp">udp</option>
              <option value="icmp">icmp</option>
              <option value="all">all</option>
            </select>
            {errors.protocol && <div id="sg-protocol-error" className="error">{errors.protocol}</div>}
          </div>
          {ports && text("sg-from", "First port", draft.fromPort, "from_port", (fromPort) => set({ fromPort }))}
          {ports && text("sg-to", "Last port", draft.toPort, "to_port", (toPort) => set({ toPort }))}
          <fieldset>
            <legend>{draft.direction === "ingress" ? "Source" : "Destination"}</legend>
            <label>
              <input type="radio" name="sg-source" checked={draft.source === "cidr"} onChange={() => set({ source: "cidr" })} />{" "}
              CIDR range
            </label>{" "}
            <label>
              <input type="radio" name="sg-source" checked={draft.source === "group"} onChange={() => set({ source: "group" })} />{" "}
              Security group
            </label>
          </fieldset>
          {draft.source === "cidr" ? (
            text("sg-cidr", "CIDR range", draft.cidr, "cidr", (cidr) => set({ cidr }))
          ) : (
            <div className="field">
              <label htmlFor="sg-group">Security group of this VPC</label>
              <select
                id="sg-group"
                value={draft.groupId}
                {...fieldA11y("sg-group", errors.source_group_id ?? errors.cidr)}
                onChange={(e) => set({ groupId: e.target.value })}
              >
                <option value="">{vpc?.groups.length ? "Choose a group" : "No group is known in this VPC"}</option>
                {(vpc?.groups ?? []).map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
              {(errors.source_group_id || errors.cidr) && (
                <div id="sg-group-error" className="error">{errors.source_group_id ?? errors.cidr}</div>
              )}
            </div>
          )}
          <div className="field">
            <label htmlFor="sg-consumers">Affected consumers</label>
            <textarea
              id="sg-consumers"
              rows={3}
              maxLength={500}
              value={draft.consumers}
              {...fieldA11y("sg-consumers", errors.affected_consumers, "sg-consumers-help")}
              onChange={(e) => set({ consumers: e.target.value })}
            />
            <div id="sg-consumers-help" className="hint">
              The platform cannot derive consumers from the inventory yet. List the applications or resources affected.
            </div>
            {errors.affected_consumers && <div id="sg-consumers-error" className="error">{errors.affected_consumers}</div>}
          </div>
          {text("sg-summary", "Summary (required)", summary, "summary", setSummary)}
          <div>
            <button className="btn primary" type="submit" ref={reviewButton} disabled={checking}>
              {checking ? "Checking…" : "Review request"}
            </button>
          </div>
        </form>
        {current?.message && <div className="notice warn" role="alert">{current.message}</div>}
        {current && Object.keys(current.errors).length > 0 && (
          <div className="notice warn" role="alert">Fix the highlighted fields.</div>
        )}
        {request.message && <div className="notice warn" role="alert">{request.message}</div>}
      </div>

      {request.reviewing && (
        <ReviewSummary
          rows={[
            { label: "Target", value: `${target.label} (${target.environment})` },
            { label: "VPC", value: vpc ? `${vpc.name} (${vpc.id})` : draft.vpcId },
            { label: "Group name", value: body.group_name },
            { label: "Rule", value: `${body.direction} ${body.protocol}${ports ? ` ${body.from_port}-${body.to_port}` : ""}` },
            { label: draft.direction === "ingress" ? "Source" : "Destination", value: body.cidr ?? body.source_group_id ?? "" },
            { label: "Affected consumers", value: body.affected_consumers },
            { label: "Summary", value: summary.trim() },
          ]}
          pending={request.pending}
          onBack={() => {
            request.close();
            reviewButton.current?.focus();
          }}
          onSubmit={() => request.submit((k) => submitSecurityGroupAction(slug, body, summary, k))}
        />
      )}
    </>
  );
}
