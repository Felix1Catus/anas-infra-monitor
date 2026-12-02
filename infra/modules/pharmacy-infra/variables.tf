###############################################################################
# Pharmacy AI Agent — infrastructure module variables
# These are exactly the knobs the web control panel exposes to the operator.
###############################################################################

variable "project" {
  description = "Name prefix applied to every resource and tag."
  type        = string
  default     = "pharmacy-ai"
}

variable "environment" {
  description = "Deployment environment (dev|staging). Production runs on the in-house DGX Spark, not here."
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging"], var.environment)
    error_message = "This module provisions cloud DEV/STAGING only; production is the on-prem DGX Spark."
  }
}

variable "region" {
  description = "AWS region."
  type        = string
  default     = "us-east-1"
}

# ----------------------------------------------------------------------------
# Networking
# ----------------------------------------------------------------------------
variable "vpc_cidr" {
  description = "CIDR for the module's VPC."
  type        = string
  default     = "10.42.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR for the public subnet the boxes live in."
  type        = string
  default     = "10.42.1.0/24"
}

variable "public_subnet_b_cidr" {
  description = "CIDR for the second public subnet (a different AZ). The ALB front door needs >= 2 subnets in different AZs; the app/GPU boxes still live in the first subnet."
  type        = string
  default     = "10.42.2.0/24"
}

variable "allowed_ssh_cidrs" {
  description = "CIDRs allowed to reach SSH (22) and the Odoo UI (8069). Lock this to your IP."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "ssh_public_key" {
  description = "Public key material for the EC2 key pair (ssh-ed25519 / ssh-rsa ...). Empty disables key-pair creation."
  type        = string
  default     = ""
}

# ----------------------------------------------------------------------------
# App / Odoo box  (the always-on anchor — plan item #1)
# ----------------------------------------------------------------------------
variable "app_instance_type" {
  description = "EC2 type for the Odoo + app box."
  type        = string
  default     = "t3.large"
}

variable "app_root_volume_gb" {
  description = "Root disk size (GiB) for the app box."
  type        = number
  default     = 40
}

# ----------------------------------------------------------------------------
# GPU box  (benchmark / fine-tune — plan item #2; start/stop to save cost)
# ----------------------------------------------------------------------------
variable "gpu_enabled" {
  description = "Whether to create the GPU box at all."
  type        = bool
  default     = true
}

variable "gpu_instance_type" {
  description = "EC2 GPU type. g5.xlarge (A10G 24GB) or g6.xlarge (L4 24GB)."
  type        = string
  default     = "g5.xlarge"

  validation {
    condition     = can(regex("^g[0-9]", var.gpu_instance_type))
    error_message = "gpu_instance_type must be a GPU family (g5.*, g6.*, ...)."
  }
}

variable "gpu_desired_state" {
  description = "Live power state of the GPU box: running | stopped. The control panel's Halt/Resume button writes this."
  type        = string
  default     = "stopped"

  validation {
    condition     = contains(["running", "stopped"], var.gpu_desired_state)
    error_message = "gpu_desired_state must be running or stopped."
  }
}

variable "gpu_data_volume_gb" {
  description = "Persistent gp3 EBS volume (GiB) for model weights/checkpoints — survives GPU stop/start."
  type        = number
  default     = 100
}

# ----------------------------------------------------------------------------
# Tags
# ----------------------------------------------------------------------------
variable "extra_tags" {
  description = "Additional tags merged onto every resource."
  type        = map(string)
  default     = {}
}
