# Anas Infra Monitor

A visual **infrastructure design studio + control-plane** for standing up and monitoring cloud
infrastructure. Design a stack on a canvas, **simulate** it (authenticate every component and surface
failure points), push it to **real `terraform apply`**, and watch it live — with persistent **direct
links** to every tool's board.

```
Design  →  Simulation  →  Publish (terraform apply)  →  Monitor
  │            │                    │                      │
  canvas    auth every item,     real infra            live chart, flowing
  + links   find failures,       on AWS                traffic, colored status,
            mint direct links                          alerts, direct links
```

## Layout
```
ui/index.html            Single-file front end (canvas designer, simulation, monitor)
control-plane/
  server.py              FastAPI backend: terraform runner (SSE), AWS SSO sign-in,
                         simulation + credentials + direct-links endpoints
  requirements.txt
infra/
  main.tf                Root stack (pharmacy-infra module + wired-in front-door)
  modules/
    pharmacy-infra/      VPC, 2 public subnets, SG, app box, start/stop GPU box, EBS
    front-door/          ALB + regional WAFv2 + CloudFront (gated by enable_front_door)
  terraform.tfvars.example
```

## Download (no Python needed)
Grab a standalone build from the [Releases page](https://github.com/Felix1Catus/anas-infra-monitor/releases):
- **Windows** — `anas-infra-monitor-windows.exe` (double-click)
- **Linux** — `anas-infra-monitor-linux` (`chmod +x` then run)

Each opens a console + a small hello window, serves the web UI on your **local network**
(`0.0.0.0:8800`, link printed on launch), and keeps a persistent **SQLite** DB (`anas_infra.db`)
next to the executable. Builds are produced by GitHub Actions (`.github/workflows/release.yml`) on
every `v*` tag. Run only on a trusted network (0.0.0.0 is reachable by other LAN machines).

## Run from source
```bash
cd control-plane
pip install -r requirements.txt          # fastapi, uvicorn, pydantic; boto3 for AWS
python app.py                            # launcher: hello window + LAN link, serves the UI
# or:  python server.py                  # localhost-only (127.0.0.1:8800)
```
Open the printed link. Without the backend the UI still runs in **simulated** mode (no real
terraform/AWS); with it, the control panel drives the real `terraform` CLI against `infra/` and
persists projects, direct links, and custom integrations in the on-disk SQLite DB.

## Canvas & integrations
- **n8n-style canvas** — drag anywhere to pan (all directions), wheel/trackpad to pan, Ctrl/⌘+wheel
  to zoom to the cursor, a Fit button, and a live minimap.
- **n8n** ships as a first-class component (Automation category).
- **➕ Add integration** — search a vetted catalogue of real services (GitLab, Datadog, Vault,
  Postgres, Kafka, Cloudflare, Sentry, …) with their real connection fields, or add a **custom**
  service that is **verified for reachability by the control-plane before it is accepted** — nothing
  is ever marked supported on faith. Added integrations persist in the DB and appear in the palette.

## The stages
- **Design** — drag components (VPC, subnets, ALB, WAF, CloudFront, EC2, GPU, EBS, Docker, EKS,
  Jenkins, Argo CD, Prometheus, Grafana, Spark), link them, edit every variable per component,
  zoom/pan the canvas, Test-config and Test-connection.
- **Simulation** — the gate before build. Enter the credentials each tool needs (held in memory on
  the control-plane for the run only — never written to the design, never logged). The run probes
  every endpoint and the AWS account, lists **failure points**, and on success mints a persistent
  **Direct link** to each item's board. Push is blocked until simulation passes.
- **Publish** — `Push & Implement` writes `terraform.tfvars.json` and runs `terraform apply`,
  streaming logs over SSE.
- **Monitor** — live req/s chart, flowing-traffic pipeline, colored asset status, incident alerts,
  Start/Stop monitoring, and the persisted **Direct links** for the stack.

## Security notes
- The backend binds to **127.0.0.1 only** and runs **real terraform** — it creates/destroys billable
  AWS resources.
- **No access keys are ever entered.** AWS auth is IAM Identity Center (SSO) **device flow** from the
  browser; you approve on AWS's own page.
- Tool credentials entered in Simulation are kept **in memory only** for the run and are never
  persisted to disk or logged. Direct links are stripped of any embedded user:pass before storage.
- For production, move tool credentials into a real secrets manager (AWS Secrets Manager / Vault).

## Create the GitHub repo
```bash
git init && git add . && git commit -m "Anas Infra Monitor: initial commit"
gh repo create "anas-infra-monitor" --private --source=. --remote=origin --push
```
(Requires `gh auth login` first. Use `--public` instead of `--private` if you want it public.)
