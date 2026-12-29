# Stage E.19 scenario 1, BEFORE: stack with no subnet yet. Validation fixture, not deployable.
# Placeholders only (see ../README.md). The variables are declared here so the AFTER file differs by one resource.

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
