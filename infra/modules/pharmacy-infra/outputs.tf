output "vpc_id" {
  description = "VPC id."
  value       = aws_vpc.this.id
}

output "app_instance_id" {
  description = "Odoo/app box instance id."
  value       = aws_instance.app.id
}

output "app_public_ip" {
  description = "Public IP of the Odoo/app box."
  value       = aws_instance.app.public_ip
}

output "odoo_url" {
  description = "Odoo UI URL once the box is provisioned."
  value       = "http://${aws_instance.app.public_ip}:8069"
}

output "gpu_instance_id" {
  description = "GPU box instance id (null when disabled)."
  value       = var.gpu_enabled ? aws_instance.gpu[0].id : null
}

output "gpu_public_ip" {
  description = "Public IP of the GPU box (null when disabled)."
  value       = var.gpu_enabled ? aws_instance.gpu[0].public_ip : null
}

output "gpu_power_state" {
  description = "Current desired power state of the GPU box."
  value       = var.gpu_enabled ? var.gpu_desired_state : "absent"
}

output "security_group_id" {
  description = "Security group id."
  value       = aws_security_group.this.id
}

output "subnet_id" {
  description = "Primary public subnet id (where the boxes live)."
  value       = aws_subnet.public.id
}

output "subnet_b_id" {
  description = "Second public subnet id (different AZ)."
  value       = aws_subnet.public_b.id
}

output "public_subnet_ids" {
  description = "Both public subnet ids — pass straight to the front-door module's ALB."
  value       = [aws_subnet.public.id, aws_subnet.public_b.id]
}
