output "network_private_subnet_id" {
  description = "Private subnet created by the network module."
  value       = module.network.private_subnet_id
}

output "sample_subnet_address" {
  description = "Address of the sample subnet that is not yet deployed."
  value       = aws_subnet.private.id
}
