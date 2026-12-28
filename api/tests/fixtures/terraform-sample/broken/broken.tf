# Deliberately invalid HCL for T-D3-04: the resource block below is never closed.
resource "aws_subnet" "broken" {
  vpc_id     = "vpc-mock-01"
  cidr_block = "10.0.8.0/24"
