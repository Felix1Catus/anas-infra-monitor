# Pharmacy AI — Dev Infrastructure (Terraform) + Control Panel Prototype

Provisions the **dev/staging** cloud for the Pharmacy AI Agent on AWS. Production
runs in-house on the DGX Spark and is deliberately **not** managed here.

## What it creates
- A VPC with a public subnet, internet gateway, route table, and a locked-down security group (SSH + Odoo `8069`).
- **App box** (`t3.large` default) — the always-on Odoo/app anchor.
- **GPU box** (`g5.xlarge` default, optional) for benchmarking / fine-tuning, with a
  **persistent gp3 model volume** that survives stop/start.
- A `aws_ec2_instance_state` resource so the GPU box can be **halted/resumed** by
  changing one variable — never rebuilt.

## Layout
```
infra/
  main.tf                     # root stack — calls the module
  terraform.tfvars.example    # copy to terraform.tfvars (or let the UI write it)
  modules/pharmacy-infra/     # the reusable module
    versions.tf  variables.tf  main.tf  outputs.tf
ui/
  index.html                  # control-panel PROTOTYPE (simulated, no AWS calls)
```

## Use the module
```hcl
module "pharmacy" {
  source            = "./modules/pharmacy-infra"
  region            = "us-east-1"
  ssh_public_key    = file("~/.ssh/id_ed25519.pub")
  allowed_ssh_cidrs = ["203.0.113.4/32"]
  gpu_instance_type = "g5.xlarge"
  gpu_desired_state = "stopped"   # "running" to power up
}
```

## Run
```bash
cd infra
cp terraform.tfvars.example terraform.tfvars   # edit values
terraform init
terraform apply
```

### Halt / resume the GPU box (no rebuild)
```bash
terraform apply -var 'gpu_desired_state=stopped'   # halt
terraform apply -var 'gpu_desired_state=running'   # resume
```

## Control-panel prototype
Open `ui/index.html` in a browser. It mirrors the real console: pick the machines and
options (it writes the matching `terraform.tfvars` live), estimate monthly cost, run a
simulated `apply`, watch each resource's state, and **halt / resume / terminate** boxes
or `destroy` the whole stack. **All state is simulated — no AWS calls are made.** Wiring
it to real Terraform (e.g. a small backend running `terraform apply`/`output -json` and
streaming logs) is the next step.
