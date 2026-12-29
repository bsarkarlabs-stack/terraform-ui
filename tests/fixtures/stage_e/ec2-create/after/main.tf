# Stage E.19 scenario 2, AFTER: the agent adds one aws_instance resource. Validation fixture, not deployable.
# Placeholders only (see ../README.md). The AMI is a placeholder, never a real image ID.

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

variable "instance_name" {
  type = string
}

variable "instance_type" {
  type = string
}

variable "ami_id" {
  type = string
}

variable "subnet_id" {
  type = string
}

resource "aws_instance" "this" {
  ami           = var.ami_id
  instance_type = var.instance_type
  subnet_id     = var.subnet_id

  tags = {
    Name      = var.instance_name
    ManagedBy = "sbe-platform"
  }
}
