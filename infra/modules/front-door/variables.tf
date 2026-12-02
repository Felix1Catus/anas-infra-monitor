###############################################################################
# Front-door module variables — ALB + WAFv2 + CloudFront in front of the app.
###############################################################################

variable "name" {
  description = "Name prefix for front-door resources."
  type        = string
  default     = "app-frontdoor"
}

variable "vpc_id" {
  description = "VPC the ALB lives in."
  type        = string
}

variable "public_subnet_ids" {
  description = "At least two public subnet ids in different AZs (ALB requirement)."
  type        = list(string)

  validation {
    condition     = length(var.public_subnet_ids) >= 2
    error_message = "An ALB needs >= 2 subnets in different AZs. Add a second public subnet."
  }
}

variable "ingress_cidrs" {
  description = "CIDRs allowed to reach the ALB on 80/443."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

# ---- Target (the app box the ALB forwards to) ------------------------------
variable "target_instance_id" {
  description = "EC2 instance id to register behind the ALB (the app/Odoo box)."
  type        = string
  default     = ""
}

variable "target_port" {
  description = "Port the app listens on."
  type        = number
  default     = 8069
}

variable "health_check_path" {
  description = "ALB target-group health check path."
  type        = string
  default     = "/web/health"
}

# ---- TLS (optional) --------------------------------------------------------
variable "certificate_arn" {
  description = "ACM cert ARN for an HTTPS:443 listener. Empty = HTTP:80 only."
  type        = string
  default     = ""
}

# ---- WAF -------------------------------------------------------------------
variable "enable_waf" {
  description = "Attach a regional WAFv2 Web ACL to the ALB."
  type        = bool
  default     = true
}

variable "waf_managed_rule_groups" {
  description = "AWS managed rule groups to enable on the Web ACL."
  type        = list(string)
  default = [
    "AWSManagedRulesCommonRuleSet",
    "AWSManagedRulesKnownBadInputsRuleSet",
    "AWSManagedRulesSQLiRuleSet",
    "AWSManagedRulesAmazonIpReputationList",
  ]
}

variable "waf_rate_limit" {
  description = "Rate-based rule: max requests per 5 min per IP."
  type        = number
  default     = 2000
}

variable "waf_default_action" {
  description = "Default action for the Web ACL: allow or block."
  type        = string
  default     = "allow"
}

# ---- CloudFront ------------------------------------------------------------
variable "enable_cloudfront" {
  description = "Put a CloudFront distribution in front of the ALB."
  type        = bool
  default     = true
}

variable "cloudfront_price_class" {
  description = "PriceClass_100 | PriceClass_200 | PriceClass_All."
  type        = string
  default     = "PriceClass_100"
}

variable "cloudfront_min_tls" {
  description = "Minimum viewer TLS policy (used with a custom cert; default cert ignores it)."
  type        = string
  default     = "TLSv1.2_2021"
}

# CloudFront-scope WAF must live in us-east-1. Pass an ARN of a CLOUDFRONT-scope
# Web ACL to attach one; the regional ACL above cannot be used by CloudFront.
variable "cloudfront_web_acl_arn" {
  description = "Optional CLOUDFRONT-scope WAFv2 Web ACL ARN (must be in us-east-1)."
  type        = string
  default     = ""
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
