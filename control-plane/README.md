# Infra control-plane (wires the panel to real terraform)

A localhost FastAPI service that runs the **real terraform CLI** against `../infra`
and streams the output to `../ui/index.html`. When the panel is served from this
backend it switches from **simulated** to **LIVE** mode automatically.

> ⚠️ LIVE mode runs real `terraform apply` / `destroy` and **creates/destroys
> billable AWS resources** using your environment's AWS credentials. There is no
> extra confirmation beyond the panel's buttons.

## Prerequisites
- `terraform` on PATH (`terraform -version`)
- AWS credentials in the environment (`aws configure`, `AWS_PROFILE`, or env vars)
- Python 3.10+

## Run
```bash
cd control-plane
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python server.py
```
Then open **http://127.0.0.1:8800** — the panel loads in LIVE mode.

First time, click **Init** (runs `terraform init`). Then set your options and hit
**terraform apply**; logs stream into the console. **Halt/Resume** flips the GPU
box's power (`gpu_desired_state`), **Terminate** runs a targeted destroy, and
**terraform destroy** tears down the stack.

## How it maps to terraform
| Panel action | Backend call | terraform |
|---|---|---|
| Push & Implement (designer) | `POST /api/design/apply` | validates graph, saves `design.json`, derives + writes `terraform.tfvars.json`, `apply -auto-approve` |
| Save design | `POST /api/design` | persists the node/edge graph to `design.json` |
| Validate | `POST /api/design/validate` | server-side graph checks (also done client-side) |
| terraform apply | `POST /api/apply` | writes `terraform.tfvars.json`, `apply -auto-approve` |
| Halt / Resume (GPU) | `POST /api/action` | sets `gpu_desired_state`, `apply -auto-approve` |
| Terminate box | `POST /api/action` | `destroy -auto-approve -target=aws_instance.<box>` |
| terraform destroy | `POST /api/action` | `destroy -auto-approve` |
| Refresh state | `GET /api/state` | parses `terraform show -json` |

The UI (`ui/index.html`) is now a visual **infrastructure designer**: drag items onto the
canvas, draw links between them, set each node's options in the inspector, **Test current
connection** to validate a link (or the whole design + backend reachability), then **Push &
Implement** to turn the graph into terraform config and apply it. The **Monitor** tab shows
live resource state, cost, and halt/resume/terminate controls. The designer derives the
module's variables from the graph (app box → `app_instance_type`, GPU node → `gpu_*`,
attached EBS → `gpu_data_volume_gb`, security group → `allowed_ssh_cidrs`). The on-prem **DGX
Spark** node is documented in the design but intentionally **not** provisioned by terraform.

## Safety choices
- Binds `127.0.0.1` only.
- UI values are written as `terraform.tfvars.json` (data, never HCL) and every
  field is validated/whitelisted, so panel input can't inject HCL.
- Terminate targets are whitelisted (`aws_instance.app`, `aws_instance.gpu[0]`).
- A run-lock rejects concurrent terraform invocations.

Configure the infra directory with `INFRA_DIR=/path/to/infra python server.py`.
