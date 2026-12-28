resource "aws_vpc" "main" {
  cidr_block = var.cidr_block

  tags = {
    Name = "sample-network"
  }
}

resource "aws_subnet" "private" {
  vpc_id     = var.vpc_id
  cidr_block = cidrsubnet(var.cidr_block, 8, 1)
}
