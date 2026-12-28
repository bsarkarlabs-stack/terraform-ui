terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {
    bucket  = "sbe-mock-state-bucket"
    key     = "sample/terraform.tfstate"
    region  = "eu-west-1"
    encrypt = true
  }
}

provider "aws" {
  region = "eu-west-1"
}

module "network" {
  source = "./modules/network"

  cidr_block = var.cidr_block
  vpc_id     = var.vpc_id
}

# Not yet deployed: this block is only a declaration in the sample repository.
resource "aws_subnet" "private" {
  vpc_id     = var.vpc_id
  cidr_block = "10.0.9.0/24"

  tags = {
    Name = "sample-private-not-deployed"
  }
}
