# Stage E.19 scenario 3, BEFORE: stack with a security group and two ingress rules. Validation fixture, not deployable.
# Placeholders only (see ../README.md). The targeted rule is app_ingress_app (port 8080).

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

variable "security_group_name" {
  type = string
}

variable "allowed_cidr" {
  type = string
}

resource "aws_security_group" "app" {
  name        = var.security_group_name
  description = "Application tier (fixture)"
  vpc_id      = var.vpc_id

  tags = {
    Name      = var.security_group_name
    ManagedBy = "sbe-platform"
  }
}

resource "aws_security_group_rule" "app_ingress_https" {
  type              = "ingress"
  description       = "HTTPS from the private network"
  from_port         = 443
  to_port           = 443
  protocol          = "tcp"
  cidr_blocks       = [var.allowed_cidr]
  security_group_id = aws_security_group.app.id
}

resource "aws_security_group_rule" "app_ingress_app" {
  type              = "ingress"
  description       = "Application port from the private network"
  from_port         = 8080
  to_port           = 8080
  protocol          = "tcp"
  cidr_blocks       = [var.allowed_cidr]
  security_group_id = aws_security_group.app.id
}
