import { MockSubnetInput, MockVpc } from "./mock-data";
import { cidrContains, cidrOverlaps, isCidr, parseCidr } from "./cidr";

export type SubnetErrors = Partial<Record<keyof MockSubnetInput, string>>;

const NAME = /^[a-zA-Z0-9][a-zA-Z0-9_-]{2,62}$/;

// Checks a subnet request against one VPC. Returns field errors; an empty object means valid.
// These are the same rules the backend will enforce later (phase M1, requirement T1-02..T1-04).
export function validateSubnet(input: MockSubnetInput, vpc: MockVpc | undefined): SubnetErrors {
  const errors: SubnetErrors = {};

  if (!vpc) {
    errors.vpcId = "Choose a VPC.";
    return errors;
  }

  if (!NAME.test(input.subnetName)) {
    errors.subnetName = "3 to 63 letters, digits, '-' or '_'; must start with a letter or digit.";
  }

  const cidr = parseCidr(input.cidr);
  const vpcCidr = parseCidr(vpc.cidr);
  if (!isCidr(cidr)) {
    errors.cidr = cidr.error;
  } else if (cidr.prefix < 16 || cidr.prefix > 28) {
    errors.cidr = "Subnet prefix must be between /16 and /28.";
  } else if (isCidr(vpcCidr) && !cidrContains(vpcCidr, cidr)) {
    errors.cidr = `Subnet must be inside the VPC range ${vpc.cidr}.`;
  } else {
    const clash = vpc.subnets.find((s) => {
      const existing = parseCidr(s.cidr);
      return isCidr(existing) && cidrOverlaps(existing, cidr);
    });
    if (clash) errors.cidr = `Overlaps existing subnet ${clash.name} (${clash.cidr}).`;
  }

  if (!vpc.azs.includes(input.az)) errors.az = "Availability zone is not in this VPC's region.";
  if (!vpc.routeTables.includes(input.routeTableId)) errors.routeTableId = "Route table does not belong to this VPC.";

  return errors;
}
