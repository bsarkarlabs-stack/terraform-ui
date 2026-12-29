# Stage E.19 scenario 4, BEFORE: a resource defined in Git and not deployed (no state exists).
# Validation fixture, not deployable. Placeholders only (see ../README.md).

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
  retention_in_days = 30

  tags = {
    Name      = var.log_group_name
    ManagedBy = "sbe-platform"
  }
}
