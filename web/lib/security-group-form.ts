// The security-group request body from the form's text values (A02). Pure, so it is unit tested. Values that do not
// apply (ports for icmp, the unused source) are not sent; the API validates what is left.
import type { SecurityGroupIn } from "./api/security-groups";

export type SecurityGroupDraft = {
  vpcId: string;
  groupName: string;
  direction: SecurityGroupIn["direction"];
  protocol: SecurityGroupIn["protocol"];
  fromPort: string;
  toPort: string;
  source: "cidr" | "group";
  cidr: string;
  groupId: string;
  consumers: string;
};

function port(text: string): number | null {
  return /^\d{1,5}$/.test(text.trim()) ? Number(text.trim()) : null;
}

export function securityGroupBody(targetKey: string, draft: SecurityGroupDraft): SecurityGroupIn {
  const ports = draft.protocol === "tcp" || draft.protocol === "udp";
  return {
    target_key: targetKey,
    vpc_id: draft.vpcId,
    group_name: draft.groupName.trim(),
    direction: draft.direction,
    protocol: draft.protocol,
    from_port: ports ? port(draft.fromPort) : null,
    to_port: ports ? port(draft.toPort) : null,
    cidr: draft.source === "cidr" ? draft.cidr.trim() || null : null,
    source_group_id: draft.source === "group" ? draft.groupId || null : null,
    affected_consumers: draft.consumers.trim(),
  };
}
