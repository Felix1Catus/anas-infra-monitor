output "alb_dns_name" {
  description = "Public DNS name of the Application Load Balancer."
  value       = aws_lb.this.dns_name
}

output "alb_arn" {
  description = "ALB ARN."
  value       = aws_lb.this.arn
}

output "target_group_arn" {
  description = "Target group ARN (register the app box here)."
  value       = aws_lb_target_group.this.arn
}

output "waf_web_acl_arn" {
  description = "Regional WAF Web ACL ARN (null when disabled)."
  value       = var.enable_waf ? aws_wafv2_web_acl.alb[0].arn : null
}

output "cloudfront_domain_name" {
  description = "CloudFront distribution domain (null when disabled)."
  value       = var.enable_cloudfront ? aws_cloudfront_distribution.this[0].domain_name : null
}

output "front_door_url" {
  description = "Public entry point: CloudFront if enabled, else the ALB."
  value = var.enable_cloudfront ? "https://${aws_cloudfront_distribution.this[0].domain_name}" : (
    var.certificate_arn != "" ? "https://${aws_lb.this.dns_name}" : "http://${aws_lb.this.dns_name}"
  )
}
