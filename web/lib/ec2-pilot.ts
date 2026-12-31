// H02 dedicated EC2 pilot eligibility. Server-only. Flag ec2_pilot (off means 404 on the API). The check is read-only:
// the API writes nothing. Every fact below is synthetic (dummy integration only). The page never reads AWS, state or Git.
import { apiPost, segment, type ApiResult } from "./api/client";

export type Ec2PilotResult = {
  ok: boolean;
  errors: Record<string, string>;
  steps_passed: string[];
  next_action: string;
  simulated: boolean;
  read_only: boolean;
};

// The values a person can change on the page. Everything else is a fixed synthetic fact (see buildEligibilityBody).
export type Ec2PilotForm = {
  stackSourceDir: string;
  region: string;
  subnetCidr: string;
  availabilityZone: string;
  imageArchitecture: string;
  rootEncrypted: boolean;
  sharedGroup: boolean;
  wildcardIam: boolean;
  stateKey: string;
};

export const SYNTHETIC_ACCOUNT = "synthetic-uat-account";
export const SYNTHETIC_VPC_ID = "vpc-synthetic0001";
export const SYNTHETIC_VPC_CIDR = "10.20.0.0/16";

export const DEFAULT_EC2_PILOT_FORM: Ec2PilotForm = {
  stackSourceDir: "17-ec2-pilot",
  region: "us-east-1",
  subnetCidr: "10.20.10.0/24",
  availabilityZone: "us-east-1a",
  imageArchitecture: "x86_64",
  rootEncrypted: true,
  sharedGroup: false,
  wildcardIam: false,
  stateKey: "uat/17-ec2-pilot/terraform.tfstate",
};

// The wording of each field the API can refuse. The API's own field names are the keys.
export const EC2_PILOT_FIELD_LABELS: Record<string, string> = {
  evidence_source: "Evidence source",
  region: "Region",
  account_ref: "AWS account reference",
  stack_source_dir: "Stack directory",
  vpc_id: "VPC",
  subnet_id: "Subnet",
  cidr: "CIDR",
  availability_zone: "Availability zone",
  image_id: "Image",
  instance_type: "Instance type",
  volumes: "Volumes",
  instance_profile: "Instance profile",
  security_group_ids: "Security groups",
  dependency: "VPC stack outputs",
  state_key: "Backend state key",
};

// Pure: turns the form into the API body. Strings are trimmed, and the synthetic facts never come from the page.
export function buildEligibilityBody(form: Ec2PilotForm) {
  const t = (value: string) => value.trim();
  return {
    evidence_source: "synthetic" as const,
    region: t(form.region),
    account_ref: SYNTHETIC_ACCOUNT,
    account_verified: true,
    stack_source_dir: t(form.stackSourceDir),
    vpc: { vpc_id: SYNTHETIC_VPC_ID, cidr: SYNTHETIC_VPC_CIDR, account_ref: SYNTHETIC_ACCOUNT, state: "available" },
    subnet: {
      subnet_id: "subnet-synthetic0001",
      vpc_id: SYNTHETIC_VPC_ID,
      cidr: t(form.subnetCidr),
      availability_zone: t(form.availabilityZone),
      state: "available",
    },
    image: { image_id: "ami-synthetic0001", architecture: t(form.imageArchitecture), verified: true },
    instance_type: { name: "t3.micro", architectures: ["x86_64", "arm64"] },
    volumes: [{ size_gib: 20, encrypted: form.rootEncrypted }],
    security_groups: [
      { group_id: "sg-synthetic0001", vpc_id: SYNTHETIC_VPC_ID, shared: form.sharedGroup, open_to_world: false },
    ],
    profile: {
      name: "synthetic-ec2-profile",
      account_ref: SYNTHETIC_ACCOUNT,
      verified: true,
      wildcard_actions: form.wildcardIam,
    },
    dependency: { state_key: "uat/01-vpc/terraform.tfstate", verified: true, outputs: ["vpc_id", "subnet_ids"] },
    state_key: t(form.stateKey),
  };
}

export function checkEc2Pilot(slug: string, form: Ec2PilotForm): Promise<ApiResult<Ec2PilotResult>> {
  return apiPost<Ec2PilotResult>(`/api/v1/projects/${segment(slug)}/ec2-pilot/eligibility`, buildEligibilityBody(form));
}

export function errorLines(errors: Record<string, string>): { label: string; message: string }[] {
  return Object.entries(errors).map(([field, message]) => ({
    label: EC2_PILOT_FIELD_LABELS[field] ?? field,
    message,
  }));
}
