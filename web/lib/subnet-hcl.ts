// The values one subnet request carries. The API validates them; this file only writes the tfvars preview.
export type SubnetInput = {
  vpcId: string;
  subnetName: string;
  cidr: string;
  az: string;
  routeTableId: string;
};

// Fixed stack template. The same text is kept in tests/fixtures/hcl/valid-subnet/main.tf,
// and a unit test fails if the two drift apart. Requests change only the tfvars file.
export const SUBNET_MAIN_TF = `# Reference output for the M1 "private subnet in existing VPC" request.
# Used as a validation fixture (task T3-01). Not a deployable stack.

terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "subnet_name" {
  type = string
}

variable "cidr_block" {
  type = string
}

variable "availability_zone" {
  type = string
}

variable "route_table_id" {
  type = string
}

resource "aws_subnet" "this" {
  vpc_id                  = var.vpc_id
  cidr_block              = var.cidr_block
  availability_zone       = var.availability_zone
  map_public_ip_on_launch = false

  tags = {
    Name      = var.subnet_name
    ManagedBy = "sbe-platform"
  }
}

resource "aws_route_table_association" "this" {
  subnet_id      = aws_subnet.this.id
  route_table_id = var.route_table_id
}
`;

// The header comment of the template names internal milestone and task IDs (T-C13 DEF-04). The preview shows the same
// template under a user-facing header. SUBNET_MAIN_TF stays the exact fixture text, which the drift test checks.
const TEMPLATE_HEADER_INTERNAL = `# Reference output for the M1 "private subnet in existing VPC" request.
# Used as a validation fixture (task T3-01). Not a deployable stack.
`;
const TEMPLATE_HEADER_USER = `# Fixed stack template for a private subnet in an existing VPC.
# Not a deployable stack on its own.
`;

export const SUBNET_MAIN_TF_PREVIEW = SUBNET_MAIN_TF.replace(TEMPLATE_HEADER_INTERNAL, TEMPLATE_HEADER_USER);

function hclString(value: string): string {
  // Values are validated before this runs; escape anyway so a bad value cannot break the file.
  return `"${value.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
}

// Builds terraform.tfvars for one request. Keys are padded so `terraform fmt` accepts the file.
export function buildSubnetTfvars(input: SubnetInput, region: string): string {
  const rows: [string, string][] = [
    ["region", region],
    ["vpc_id", input.vpcId],
    ["subnet_name", input.subnetName],
    ["cidr_block", input.cidr],
    ["availability_zone", input.az],
    ["route_table_id", input.routeTableId],
  ];
  const width = Math.max(...rows.map(([key]) => key.length));
  return rows.map(([key, value]) => `${key.padEnd(width)} = ${hclString(value)}`).join("\n") + "\n";
}
