###############################################################################
# Pharmacy AI Agent — dev/staging infrastructure (AWS)
#
# Brings up: VPC + public subnet + IGW, a security group, an optional SSH key
# pair, the always-on Odoo/app box, and an optional GPU box with a persistent
# model volume. The GPU box's power state is driven by var.gpu_desired_state so
# the web control panel can halt / resume it without destroying anything.
###############################################################################

locals {
  name = "${var.project}-${var.environment}"

  tags = merge(
    {
      Project     = var.project
      Environment = var.environment
      ManagedBy   = "terraform"
      Module      = "pharmacy-infra"
    },
    var.extra_tags,
  )

  create_key = var.ssh_public_key != ""
}

# --- Latest Ubuntu 24.04 LTS AMI (Canonical) --------------------------------
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

# --- Networking -------------------------------------------------------------
resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = merge(local.tags, { Name = "${local.name}-vpc" })
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = merge(local.tags, { Name = "${local.name}-igw" })
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.this.id
  cidr_block              = var.public_subnet_cidr
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = true
  tags                    = merge(local.tags, { Name = "${local.name}-public" })
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }

  tags = merge(local.tags, { Name = "${local.name}-public-rt" })
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# Second public subnet in a different AZ — the ALB front door requires >= 2.
resource "aws_subnet" "public_b" {
  vpc_id                  = aws_vpc.this.id
  cidr_block              = var.public_subnet_b_cidr
  availability_zone       = data.aws_availability_zones.available.names[1]
  map_public_ip_on_launch = true
  tags                    = merge(local.tags, { Name = "${local.name}-public-b" })
}

resource "aws_route_table_association" "public_b" {
  subnet_id      = aws_subnet.public_b.id
  route_table_id = aws_route_table.public.id
}

# --- Security group ---------------------------------------------------------
resource "aws_security_group" "this" {
  name        = "${local.name}-sg"
  description = "Pharmacy AI dev: SSH + Odoo UI from allowed CIDRs"
  vpc_id      = aws_vpc.this.id

  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = var.allowed_ssh_cidrs
  }

  ingress {
    description = "Odoo UI"
    from_port   = 8069
    to_port     = 8069
    protocol    = "tcp"
    cidr_blocks = var.allowed_ssh_cidrs
  }

  egress {
    description = "All outbound"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.tags, { Name = "${local.name}-sg" })
}

# --- SSH key pair (optional) ------------------------------------------------
resource "aws_key_pair" "this" {
  count      = local.create_key ? 1 : 0
  key_name   = "${local.name}-key"
  public_key = var.ssh_public_key
  tags       = local.tags
}

# --- App / Odoo box (always on) ---------------------------------------------
resource "aws_instance" "app" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.app_instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.this.id]
  key_name               = local.create_key ? aws_key_pair.this[0].key_name : null

  root_block_device {
    volume_type = "gp3"
    volume_size = var.app_root_volume_gb
    encrypted   = true
  }

  tags = merge(local.tags, {
    Name = "${local.name}-app"
    Role = "odoo-app"
  })
}

# --- GPU box (optional, start/stop) -----------------------------------------
resource "aws_instance" "gpu" {
  count                  = var.gpu_enabled ? 1 : 0
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.gpu_instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.this.id]
  key_name               = local.create_key ? aws_key_pair.this[0].key_name : null

  root_block_device {
    volume_type = "gp3"
    volume_size = 60
    encrypted   = true
  }

  tags = merge(local.tags, {
    Name = "${local.name}-gpu"
    Role = "gpu-bench-finetune"
  })

  # Power state is controlled separately so stop/start never rebuilds the box.
  lifecycle {
    ignore_changes = [instance_state]
  }
}

# Persistent model/checkpoint volume — survives GPU stop/start.
resource "aws_ebs_volume" "gpu_data" {
  count             = var.gpu_enabled ? 1 : 0
  availability_zone = aws_instance.gpu[0].availability_zone
  size              = var.gpu_data_volume_gb
  type              = "gp3"
  encrypted         = true
  tags              = merge(local.tags, { Name = "${local.name}-gpu-data" })
}

resource "aws_volume_attachment" "gpu_data" {
  count       = var.gpu_enabled ? 1 : 0
  device_name = "/dev/sdf"
  volume_id   = aws_ebs_volume.gpu_data[0].id
  instance_id = aws_instance.gpu[0].id
}

# The Halt / Resume control: flips the GPU box between running and stopped.
resource "aws_ec2_instance_state" "gpu" {
  count       = var.gpu_enabled ? 1 : 0
  instance_id = aws_instance.gpu[0].id
  state       = var.gpu_desired_state
}
