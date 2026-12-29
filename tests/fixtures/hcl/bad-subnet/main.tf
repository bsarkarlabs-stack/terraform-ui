# Known-bad fixture for scripts/check-hcl.sh. The script must exit non-zero on it.
# fmt: indentation and "=" alignment are not canonical, so terraform fmt -check fails.
# validate: var.subnet_cidr is referenced but never declared, so terraform validate fails.

terraform {
required_version=">= 1.6.0"

  required_providers {
    aws = {
source = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
region=var.region
}

variable "region" {
type = string
}

variable "vpc_id" {
  type = string
}

variable "availability_zone" {
  type = string
}

resource "aws_subnet" "this" {
  vpc_id = var.vpc_id
  cidr_block = var.subnet_cidr
  availability_zone = var.availability_zone
}
