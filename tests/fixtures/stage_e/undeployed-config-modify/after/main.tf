# Stage E.19 scenario 4, AFTER: the agent changes retention_in_days from 30 to 90 in the Git definition only.
# The resource is not deployed, so no state is involved. Validation fixture, not deployable.
# Placeholders only (see ../README.md).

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

variable "log_group_name" {
  type = string
}

resource "aws_cloudwatch_log_group" "app" {
  name              = var.log_group_name
  retention_in_days = 90

  tags = {
    Name      = var.log_group_name
    ManagedBy = "sbe-platform"
  }
}
