variable "vpc_id" {
  type        = string
  description = "Mock VPC identifier used by the sample stack."
  default     = "vpc-mock-01"
}

variable "cidr_block" {
  type        = string
  description = "CIDR block of the sample network."
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  type    = list(string)
  default = ["eu-west-1a", "eu-west-1b"]
}

variable "tags" {
  type    = map(string)
  default = {}
}
