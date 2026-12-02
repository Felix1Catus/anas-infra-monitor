###############################################################################
# Root stack — consumes the pharmacy-infra module.
# The web control panel writes terraform.tfvars (see terraform.tfvars.example)
# and runs `terraform apply` behind the scenes.
###############################################################################

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.40.0"
    }
  }
  # For team use, point this at a real backend:
  # backend "s3" {
  #   bucket = "pharmacy-ai-tfstate"
  #   key    = "dev/terraform.tfstate"
  #   region = "us-east-1"
  # }
}

provider "aws" {
  region = var.region
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "ssh_public_key" {
  type    = string
  default = ""
}

variable "allowed_ssh_cidrs" {
  type    = list(string)
  default = ["0.0.0.0/0"]
}

variable "app_instance_type" {
  type    = string
  default = "t3.large"
}

variable "gpu_enabled" {
  type    = bool
  default = true
}

variable "gpu_instance_type" {
  type    = string
  default = "g5.xlarge"
}

variable "gpu_desired_state" {
  type    = string
  default = "stopped"
}

variable "gpu_data_volume_gb" {
  type    = number
  default = 100
}

# --- Front door (ALB + WAF + CloudFront) ------------------------------------
variable "enable_front_door" {
  type    = bool
  default = false
}

variable "front_door_ingress_cidrs" {
  type    = list(string)
  default = ["0.0.0.0/0"]
}

variable "enable_waf" {
  type    = bool
  default = true
}

variable "waf_rate_limit" {
  type    = number
  default = 2000
}

variable "enable_cloudfront" {
  type    = bool
  default = true
}

variable "certificate_arn" {
  type    = string
  default = ""
}

module "pharmacy" {
  source = "./modules/pharmacy-infra"

  region             = var.region
  environment        = "dev"
  ssh_public_key     = var.ssh_public_key
  allowed_ssh_cidrs  = var.allowed_ssh_cidrs
  app_instance_type  = var.app_instance_type
  gpu_enabled        = var.gpu_enabled
  gpu_instance_type  = var.gpu_instance_type
  gpu_desired_state  = var.gpu_desired_state
  gpu_data_volume_gb = var.gpu_data_volume_gb
}

module "front_door" {
  source = "./modules/front-door"
  count  = var.enable_front_door ? 1 : 0

  name               = "anas-infra"
  vpc_id             = module.pharmacy.vpc_id
  public_subnet_ids  = module.pharmacy.public_subnet_ids
  ingress_cidrs      = var.front_door_ingress_cidrs
  target_instance_id = module.pharmacy.app_instance_id
  target_port        = 8069
  health_check_path  = "/web/health"
  certificate_arn    = var.certificate_arn
  enable_waf         = var.enable_waf
  waf_rate_limit     = var.waf_rate_limit
  enable_cloudfront  = var.enable_cloudfront
}

output "front_door_url" {
  value = var.enable_front_door ? module.front_door[0].front_door_url : null
}

output "front_door_alb_dns" {
  value = var.enable_front_door ? module.front_door[0].alb_dns_name : null
}

output "front_door_cloudfront_domain" {
  value = var.enable_front_door ? module.front_door[0].cloudfront_domain_name : null
}

output "odoo_url" {
  value = module.pharmacy.odoo_url
}

output "app_public_ip" {
  value = module.pharmacy.app_public_ip
}

output "gpu_public_ip" {
  value = module.pharmacy.gpu_public_ip
}

output "gpu_power_state" {
  value = module.pharmacy.gpu_power_state
}
