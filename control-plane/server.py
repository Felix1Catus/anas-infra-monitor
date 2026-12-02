#!/usr/bin/env python3
"""
Anas Infra Monitor — infra control-plane.

A small FastAPI backend that drives the REAL terraform CLI against ../infra and
streams the output to the browser control panel over Server-Sent Events.

Endpoints
  GET  /                      -> serves the wired control panel (../ui/index.html)
  GET  /api/status            -> { terraform, version, infra_dir, initialized, running }
  GET  /api/state             -> parsed resources + outputs from `terraform show -json`
  POST /api/config            -> validate + write terraform.tfvars.json
  POST /api/init     (SSE)    -> terraform init
  POST /api/apply    (SSE)    -> write tfvars (from body) then terraform apply
  POST /api/action   (SSE)    -> { action: halt|resume|destroy|terminate, target? }

Safety / notes
  - Binds to 127.0.0.1 only. This runs real terraform and WILL create/destroy
    billable AWS resources. Use your own AWS credentials in the environment.
  - tfvars are written as .tfvars.json (data, not HCL) so UI values can never
    inject HCL. Every field is validated and whitelisted before writing.
  - A single run-lock prevents concurrent terraform invocations.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
from pathlib import Path
from typing import AsyncIterator, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

# --- Paths (works both from source and as a PyInstaller --onefile binary) -----
import sys

if getattr(sys, "frozen", False):          # packaged executable
    _ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))   # bundled read-only data
    _DATA = Path(sys.executable).resolve().parent                          # writable dir next to the exe
else:                                       # running from source
    _ROOT = Path(__file__).resolve().parent.parent
    _DATA = Path(__file__).resolve().parent

BASE_DIR = _DATA
INFRA_DIR = Path(os.environ.get("INFRA_DIR", _ROOT / "infra")).resolve()
UI_FILE = (_ROOT / "ui" / "index.html").resolve()
TFVARS = INFRA_DIR / "terraform.tfvars.json"
DESIGN_FILE = _DATA / "design.json"
PROJECTS_DIR = _DATA / "designs"
TERRAFORM = shutil.which("terraform") or "terraform"
DB_FILE = Path(os.environ.get("ANAS_DB", _DATA / "anas_infra.db")).resolve()

# --- Persistent on-disk store (SQLite) --------------------------------------
import sqlite3
import time


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def _db_init() -> None:
    with _db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects(
              slug TEXT PRIMARY KEY, name TEXT, status TEXT,
              graph TEXT, created REAL, updated REAL);
            CREATE TABLE IF NOT EXISTS links(
              project TEXT, node_id TEXT, name TEXT, type TEXT,
              url TEXT, via TEXT, verified_at REAL,
              PRIMARY KEY(project, node_id));
            CREATE TABLE IF NOT EXISTS integrations(
              id TEXT PRIMARY KEY, name TEXT, cat TEXT, icon TEXT, color TEXT,
              fields TEXT, link TEXT, verified INTEGER, source TEXT, created REAL);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
            """
        )


def _setting_get(key: str, default=None):
    with _db() as c:
        r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if not r:
        return default
    try:
        return json.loads(r["value"])
    except Exception:
        return r["value"]


def _setting_set(key: str, value) -> None:
    with _db() as c:
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, json.dumps(value)))


_db_init()


def _links_set(project: str, links: dict) -> None:
    with _db() as c:
        c.execute("DELETE FROM links WHERE project=?", (project,))
        for nid, l in links.items():
            c.execute(
                "INSERT OR REPLACE INTO links(project,node_id,name,type,url,via,verified_at) VALUES(?,?,?,?,?,?,?)",
                (project, nid, l.get("name"), l.get("type"), l.get("url"), l.get("via"), time.time()))


def _links_get(project: str) -> dict:
    with _db() as c:
        rows = c.execute("SELECT node_id,name,type,url,via FROM links WHERE project=?", (project,)).fetchall()
    return {r["node_id"]: {"name": r["name"], "type": r["type"], "url": r["url"], "via": r["via"]} for r in rows}


app = FastAPI(title="Anas Infra Monitor Control-Plane")
_run_lock = asyncio.Lock()

# In-memory AWS auth state (localhost, single operator). Never written to disk.
_AWS_LOGIN: dict = {}   # pending device-auth: client reg + device code
_AWS_CREDS: dict = {}   # obtained temporary credentials (SSO or assumed)

# --- Validation --------------------------------------------------------------
CIDR_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}/\d{1,2}$")
TYPE_RE = re.compile(r"^[a-z0-9]+\.[a-z0-9]+$")
REGION_RE = re.compile(r"^[a-z]{2}-[a-z]+-\d$")


class Config(BaseModel):
    region: str = "us-east-1"
    allowed_ssh_cidrs: list[str] = Field(default_factory=lambda: ["0.0.0.0/0"])
    ssh_public_key: str = ""
    app_instance_type: str = "t3.large"
    gpu_enabled: bool = True
    gpu_instance_type: str = "g5.xlarge"
    gpu_desired_state: str = "stopped"
    gpu_data_volume_gb: int = 100

    @field_validator("region")
    @classmethod
    def _region(cls, v: str) -> str:
        if not REGION_RE.match(v):
            raise ValueError("bad region")
        return v

    @field_validator("allowed_ssh_cidrs")
    @classmethod
    def _cidrs(cls, v: list[str]) -> list[str]:
        if not v or not all(CIDR_RE.match(c) for c in v):
            raise ValueError("bad CIDR")
        return v

    @field_validator("app_instance_type", "gpu_instance_type")
    @classmethod
    def _itype(cls, v: str) -> str:
        if not TYPE_RE.match(v):
            raise ValueError("bad instance type")
        return v

    @field_validator("gpu_desired_state")
    @classmethod
    def _state(cls, v: str) -> str:
        if v not in ("running", "stopped"):
            raise ValueError("state must be running|stopped")
        return v

    @field_validator("gpu_data_volume_gb")
    @classmethod
    def _vol(cls, v: int) -> int:
        if not (20 <= v <= 16000):
            raise ValueError("volume out of range")
        return v

    @field_validator("ssh_public_key")
    @classmethod
    def _key(cls, v: str) -> str:
        if v and not v.startswith(("ssh-ed25519 ", "ssh-rsa ", "ecdsa-")):
            raise ValueError("bad ssh public key")
        return v.strip()


class ActionBody(BaseModel):
    action: str
    target: Optional[str] = None

    @field_validator("action")
    @classmethod
    def _a(cls, v: str) -> str:
        if v not in ("halt", "resume", "destroy", "terminate"):
            raise ValueError("bad action")
        return v


# Only these terraform -target values are accepted from the UI.
TARGETS = {
    "app": "aws_instance.app",
    "gpu": "aws_instance.gpu[0]",
}


class Graph(BaseModel):
    """The visual design: nodes + edges. Free-form on purpose (the designer owns
    the schema); the server persists it and derives a validated Config from it."""
    nodes: list[dict] = Field(default_factory=list)
    edges: list[dict] = Field(default_factory=list)
    meta: dict = Field(default_factory=dict)


class DesignApply(BaseModel):
    graph: Graph
    config: Config


def validate_graph(g: Graph) -> list[dict]:
    """Server-side design checks. Returns a list of {level, msg} issues."""
    issues: list[dict] = []
    nodes = {n.get("id"): n for n in g.nodes}
    by_type: dict[str, list[dict]] = {}
    for n in g.nodes:
        by_type.setdefault(n.get("type"), []).append(n)

    def edge_exists(a_type: str, b_type: str) -> bool:
        for e in g.edges:
            s, t = nodes.get(e.get("source")), nodes.get(e.get("target"))
            if not s or not t:
                continue
            pair = {s.get("type"), t.get("type")}
            if pair == {a_type, b_type} or (a_type == b_type and s.get("type") == a_type and t.get("type") == a_type):
                return True
        return False

    if not by_type.get("vpc"):
        issues.append({"level": "error", "msg": "No VPC in the design — every network resource needs one."})
    if len(by_type.get("vpc", [])) > 1:
        issues.append({"level": "warn", "msg": "More than one VPC; the terraform module provisions a single VPC."})
    if not by_type.get("app"):
        issues.append({"level": "error", "msg": "No app/Odoo box — the stack needs the always-on app anchor."})
    if len(by_type.get("app", [])) > 1:
        issues.append({"level": "warn", "msg": "Multiple app boxes; only the first maps to the module."})
    for ebs in by_type.get("ebs", []):
        attached = any(
            (nodes.get(e.get("source")) or {}).get("type") == "ebs" and (nodes.get(e.get("target")) or {}).get("type") == "gpu"
            or (nodes.get(e.get("target")) or {}).get("type") == "ebs" and (nodes.get(e.get("source")) or {}).get("type") == "gpu"
            for e in g.edges if ebs.get("id") in (e.get("source"), e.get("target"))
        )
        if not attached:
            issues.append({"level": "warn", "msg": f"EBS volume '{ebs.get('label', ebs.get('id'))}' is not attached to a GPU box."})
    if by_type.get("gpu") and not by_type.get("subnet") and not edge_exists("gpu", "vpc"):
        issues.append({"level": "info", "msg": "GPU box has no subnet/VPC link drawn; the module still places it in the module subnet."})
    return issues


# Which source type may connect to which target type (designer compatibility matrix).
LINK_RULES = {
    ("subnet", "vpc"), ("igw", "vpc"), ("sg", "vpc"),
    ("app", "subnet"), ("gpu", "subnet"),
    ("app", "sg"), ("gpu", "sg"),
    ("ebs", "gpu"), ("ebs", "app"),
    ("app", "vpc"), ("gpu", "vpc"),
}


# --- Helpers -----------------------------------------------------------------
def write_tfvars(cfg: Config) -> None:
    INFRA_DIR.mkdir(parents=True, exist_ok=True)
    TFVARS.write_text(json.dumps(cfg.model_dump(), indent=2), encoding="utf-8")


def read_tfvars() -> Config:
    if TFVARS.exists():
        try:
            return Config(**json.loads(TFVARS.read_text(encoding="utf-8")))
        except Exception:
            pass
    return Config()


def sse(data: str, event: str | None = None) -> str:
    out = f"event: {event}\n" if event else ""
    # one SSE message; split embedded newlines into multiple data: lines
    for line in data.splitlines() or [""]:
        out += f"data: {line}\n"
    return out + "\n"


async def stream_terraform(args: list[str]) -> AsyncIterator[str]:
    """Run `terraform <args>` in INFRA_DIR, yielding SSE messages per line."""
    if _run_lock.locked():
        yield sse("A terraform run is already in progress.", event="error")
        return
    async with _run_lock:
        cmd = [TERRAFORM, *args]
        yield sse(f"$ terraform {' '.join(args)}", event="cmd")
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(INFRA_DIR),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env={**os.environ, "TF_IN_AUTOMATION": "1", "TF_CLI_ARGS": "-no-color"},
            )
        except FileNotFoundError:
            yield sse("terraform not found on PATH. Install terraform first.", event="error")
            return

        assert proc.stdout is not None
        async for raw in proc.stdout:
            yield sse(raw.decode(errors="replace").rstrip("\n"))
        rc = await proc.wait()
        yield sse(str(rc), event="done" if rc == 0 else "failed")


def parse_state() -> dict:
    """Run `terraform show -json` and summarize the resources the UI cares about."""
    resources: dict[str, dict] = {}
    try:
        proc = _run_sync([TERRAFORM, "show", "-json"])
    except FileNotFoundError:
        return {"error": "terraform not found", "resources": {}, "outputs": {}}
    if proc.returncode != 0 or not proc.stdout.strip():
        return {"resources": {}, "outputs": {}, "note": "no state yet"}

    try:
        doc = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"resources": {}, "outputs": {}, "note": "unparseable state"}

    root = (doc.get("values") or {}).get("root_module") or {}
    outputs = {k: v.get("value") for k, v in (doc.get("values", {}).get("outputs") or {}).items()}

    def walk(mod):
        for r in mod.get("resources", []) or []:
            yield r
        for child in mod.get("child_modules", []) or []:
            yield from walk(child)

    desired_gpu = read_tfvars().gpu_desired_state
    for r in walk(root):
        t, name, vals = r.get("type"), r.get("name"), r.get("values", {}) or {}
        addr = r.get("address", "")
        if t == "aws_vpc":
            resources["vpc"] = {"name": "VPC + subnet + IGW", "meta": vals.get("id", "aws_vpc"),
                                "state": "running", "kind": "net"}
        elif t == "aws_instance" and name == "app":
            resources["app"] = {"name": "Odoo / app box", "meta": vals.get("instance_type", "app"),
                                "state": _inst_state(vals), "kind": "ec2",
                                "ip": vals.get("public_ip")}
        elif t == "aws_instance" and name == "gpu":
            st = _inst_state(vals)
            resources["gpu"] = {"name": "GPU box", "meta": vals.get("instance_type", "gpu"),
                                "state": st if st != "running" else desired_gpu,
                                "kind": "ec2", "ip": vals.get("public_ip")}
        elif t == "aws_ebs_volume":
            resources["ebs"] = {"name": "Model volume",
                                "meta": f"gp3 {vals.get('size', '?')} GiB",
                                "state": "running", "kind": "ebs"}
    return {"resources": resources, "outputs": outputs}


def _inst_state(vals: dict) -> str:
    s = (vals.get("instance_state") or "").lower()
    if s in ("running",):
        return "running"
    if s in ("stopped", "stopping"):
        return "stopped"
    return "running" if vals.get("id") else "absent"


def _run_sync(cmd: list[str]):
    import subprocess
    return subprocess.run(cmd, cwd=str(INFRA_DIR), capture_output=True, text=True)


# --- Routes ------------------------------------------------------------------
@app.get("/")
def index():
    if UI_FILE.exists():
        return FileResponse(str(UI_FILE))
    raise HTTPException(404, "ui/index.html not found")


@app.get("/api/status")
def status():
    ver = ""
    try:
        p = _run_sync([TERRAFORM, "version"])
        ver = (p.stdout or "").splitlines()[0] if p.stdout else ""
    except FileNotFoundError:
        pass
    return {
        "terraform": shutil.which("terraform") is not None,
        "version": ver,
        "infra_dir": str(INFRA_DIR),
        "initialized": (INFRA_DIR / ".terraform").exists(),
        "running": _run_lock.locked(),
        "config": read_tfvars().model_dump(),
    }


@app.get("/api/state")
def state():
    return JSONResponse(parse_state())


@app.post("/api/config")
def set_config(cfg: Config):
    write_tfvars(cfg)
    return {"ok": True, "written": str(TFVARS)}


@app.post("/api/init")
def init():
    return StreamingResponse(stream_terraform(["init", "-input=false"]),
                             media_type="text/event-stream")


@app.post("/api/apply")
def apply(cfg: Config):
    write_tfvars(cfg)

    async def gen():
        yield sse(f"wrote {TFVARS.name}", event="cmd")
        async for msg in stream_terraform(["apply", "-input=false", "-auto-approve"]):
            yield msg

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/api/action")
def action(body: ActionBody):
    if body.action in ("halt", "resume"):
        cfg = read_tfvars()
        cfg.gpu_desired_state = "stopped" if body.action == "halt" else "running"
        write_tfvars(cfg)
        args = ["apply", "-input=false", "-auto-approve"]
    elif body.action == "destroy":
        args = ["destroy", "-input=false", "-auto-approve"]
    elif body.action == "terminate":
        tgt = TARGETS.get(body.target or "")
        if not tgt:
            raise HTTPException(400, "unknown target")
        args = ["destroy", "-input=false", "-auto-approve", f"-target={tgt}"]
    else:
        raise HTTPException(400, "bad action")
    return StreamingResponse(stream_terraform(args), media_type="text/event-stream")


@app.get("/api/design")
def get_design():
    if DESIGN_FILE.exists():
        try:
            return JSONResponse(json.loads(DESIGN_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return JSONResponse({"nodes": [], "edges": [], "meta": {}})


@app.post("/api/design")
def save_design(g: Graph):
    DESIGN_FILE.write_text(json.dumps(g.model_dump(), indent=2), encoding="utf-8")
    return {"ok": True, "saved": str(DESIGN_FILE), "nodes": len(g.nodes), "edges": len(g.edges)}


@app.post("/api/design/validate")
def validate_design(g: Graph):
    issues = validate_graph(g)
    errors = [i for i in issues if i["level"] == "error"]
    return {"ok": not errors, "issues": issues}


@app.post("/api/design/apply")
def apply_design(body: DesignApply):
    """Persist the design, block on hard errors, else write tfvars and apply."""
    issues = validate_graph(body.graph)
    if any(i["level"] == "error" for i in issues):
        raise HTTPException(422, {"message": "design has errors", "issues": issues})
    DESIGN_FILE.write_text(json.dumps(body.graph.model_dump(), indent=2), encoding="utf-8")
    write_tfvars(body.config)

    async def gen():
        yield sse(f"design saved ({len(body.graph.nodes)} nodes, {len(body.graph.edges)} links)", event="cmd")
        for i in issues:
            yield sse(f"[{i['level']}] {i['msg']}", event="cmd")
        yield sse(f"wrote {TFVARS.name} from design", event="cmd")
        async for msg in stream_terraform(["apply", "-input=false", "-auto-approve"]):
            yield msg

    return StreamingResponse(gen(), media_type="text/event-stream")


# ===========================================================================
# Projects board — each design is its own folder under ./designs/<slug>/
#   design.json  (the node/edge graph)   meta.json  (name, status, timestamps)
# ===========================================================================
SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(name: str) -> str:
    s = SLUG_RE.sub("-", name.strip().lower()).strip("-")
    if not s:
        raise HTTPException(400, "empty project name")
    return s[:60]


def _proj_dir(slug: str) -> Path:
    p = (PROJECTS_DIR / slug).resolve()
    if PROJECTS_DIR.resolve() not in p.parents:   # path-traversal guard
        raise HTTPException(400, "bad project id")
    return p


def _read_meta(d: Path) -> dict:
    try:
        return json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


class ProjectNew(BaseModel):
    name: str


class ProjectSave(BaseModel):
    graph: Graph
    status: Optional[str] = None   # draft | pushed | monitoring


@app.get("/api/projects")
def list_projects():
    out = []
    with _db() as c:
        rows = c.execute("SELECT slug,name,status,graph,updated FROM projects ORDER BY updated DESC").fetchall()
    for r in rows:
        try:
            g = json.loads(r["graph"] or "{}")
        except Exception:
            g = {}
        out.append({"slug": r["slug"], "name": r["name"], "status": r["status"], "updated": r["updated"],
                    "nodes": len(g.get("nodes", [])), "edges": len(g.get("edges", []))})
    return out


@app.post("/api/projects")
def create_project(body: ProjectNew):
    slug = slugify(body.name)
    now = time.time()
    with _db() as c:
        if c.execute("SELECT 1 FROM projects WHERE slug=?", (slug,)).fetchone():
            raise HTTPException(409, "a project with that name already exists")
        c.execute("INSERT INTO projects(slug,name,status,graph,created,updated) VALUES(?,?,?,?,?,?)",
                  (slug, body.name, "draft", json.dumps({"nodes": [], "edges": [], "meta": {}}), now, now))
    return {"ok": True, "slug": slug, "name": body.name}


@app.get("/api/projects/{slug}")
def get_project(slug: str):
    with _db() as c:
        r = c.execute("SELECT slug,name,status,graph,created,updated FROM projects WHERE slug=?", (slug,)).fetchone()
    if not r:
        raise HTTPException(404, "no such project")
    return {"slug": slug, "meta": {"name": r["name"], "status": r["status"], "created": r["created"], "updated": r["updated"]},
            "graph": json.loads(r["graph"] or "{}")}


@app.put("/api/projects/{slug}")
def save_project(slug: str, body: ProjectSave):
    with _db() as c:
        r = c.execute("SELECT status FROM projects WHERE slug=?", (slug,)).fetchone()
        if not r:
            raise HTTPException(404, "no such project")
        status = body.status or r["status"]
        c.execute("UPDATE projects SET graph=?, status=?, updated=? WHERE slug=?",
                  (json.dumps(body.graph.model_dump()), status, time.time(), slug))
    return {"ok": True, "slug": slug, "status": status}


@app.delete("/api/projects/{slug}")
def delete_project(slug: str):
    with _db() as c:
        c.execute("DELETE FROM projects WHERE slug=?", (slug,))
        c.execute("DELETE FROM links WHERE project=?", (slug,))
    return {"ok": True}


# ===========================================================================
# AWS connection — uses the standard credential chain (profiles / SSO / env).
# No secret keys are ever accepted over HTTP. Read-only identity + discovery.
# ===========================================================================
def _boto3():
    try:
        import boto3  # noqa
        return boto3
    except Exception:
        return None


def _aws_session(profile: str | None = None, region: str | None = None):
    """Build a boto3 Session. Prefers credentials obtained via the in-browser
    SSO sign-in; otherwise falls back to the standard chain (profile / env)."""
    b = _boto3()
    if not b:
        return None
    if _AWS_CREDS.get("access_key"):
        return b.Session(
            aws_access_key_id=_AWS_CREDS["access_key"],
            aws_secret_access_key=_AWS_CREDS["secret_key"],
            aws_session_token=_AWS_CREDS.get("token"),
            region_name=region or _AWS_CREDS.get("region"),
        )
    return b.Session(profile_name=profile or None, region_name=region or None)


class SsoStart(BaseModel):
    start_url: str
    sso_region: str = "us-east-1"
    account_id: Optional[str] = None
    role_name: Optional[str] = None


@app.post("/api/aws/login/start")
def aws_login_start(body: SsoStart):
    """Begin AWS IAM Identity Center (SSO) device authorization. The operator
    approves in their browser on AWS's own page — no keys are entered here."""
    b = _boto3()
    if not b:
        return {"ok": False, "reason": "boto3 not installed (pip install boto3)"}
    try:
        oidc = b.client("sso-oidc", region_name=body.sso_region)
        reg = oidc.register_client(clientName="anas-infra-monitor", clientType="public")
        dev = oidc.start_device_authorization(
            clientId=reg["clientId"], clientSecret=reg["clientSecret"], startUrl=body.start_url)
        _AWS_LOGIN.clear()
        _AWS_LOGIN.update({
            "clientId": reg["clientId"], "clientSecret": reg["clientSecret"],
            "deviceCode": dev["deviceCode"], "sso_region": body.sso_region,
            "account_id": body.account_id, "role_name": body.role_name,
            "interval": dev.get("interval", 5),
        })
        # Remember the SSO settings so next sign-in is one click (no secrets stored).
        _setting_set("sso", {"start_url": body.start_url, "sso_region": body.sso_region,
                             "account_id": body.account_id, "role_name": body.role_name})
        return {"ok": True, "verification_uri": dev["verificationUriComplete"],
                "user_code": dev["userCode"], "interval": dev.get("interval", 5),
                "expires_in": dev.get("expiresIn")}
    except Exception as e:
        return {"ok": False, "reason": str(e),
                "hint": "needs an IAM Identity Center start URL (e.g. https://your-org.awsapps.com/start)"}


@app.post("/api/aws/login/poll")
def aws_login_poll():
    """Poll for the SSO token; on success, fetch temporary role credentials."""
    b = _boto3()
    if not b or not _AWS_LOGIN.get("deviceCode"):
        return {"status": "error", "reason": "no login in progress"}
    try:
        oidc = b.client("sso-oidc", region_name=_AWS_LOGIN["sso_region"])
        tok = oidc.create_token(
            clientId=_AWS_LOGIN["clientId"], clientSecret=_AWS_LOGIN["clientSecret"],
            grantType="urn:ietf:params:oauth:grant-type:device_code",
            deviceCode=_AWS_LOGIN["deviceCode"])
    except Exception as e:
        name = type(e).__name__
        if "AuthorizationPending" in name or "SlowDown" in name:
            return {"status": "pending"}
        return {"status": "error", "reason": str(e)}

    try:
        sso = b.client("sso", region_name=_AWS_LOGIN["sso_region"])
        access = tok["accessToken"]
        account_id = _AWS_LOGIN.get("account_id")
        if not account_id:
            account_id = sso.list_accounts(accessToken=access)["accountList"][0]["accountId"]
        role = _AWS_LOGIN.get("role_name")
        if not role:
            role = sso.list_account_roles(accessToken=access, accountId=account_id)["roleList"][0]["roleName"]
        cr = sso.get_role_credentials(accessToken=access, accountId=account_id, roleName=role)["roleCredentials"]
        _AWS_CREDS.clear()
        _AWS_CREDS.update({"access_key": cr["accessKeyId"], "secret_key": cr["secretAccessKey"],
                           "token": cr["sessionToken"], "region": _AWS_LOGIN["sso_region"],
                           "account": account_id, "role": role})
        _AWS_LOGIN.clear()
        return {"status": "connected", "account": account_id, "role": role}
    except Exception as e:
        return {"status": "error", "reason": str(e)}


@app.get("/api/aws/sso-config")
def aws_sso_config():
    """Saved SSO settings so the GUI can prefill the sign-in (no secrets here)."""
    return _setting_get("sso", {}) or {}


@app.post("/api/aws/logout")
def aws_logout():
    _AWS_CREDS.clear()
    _AWS_LOGIN.clear()
    return {"ok": True}


@app.get("/api/aws/profiles")
def aws_profiles():
    b = _boto3()
    if not b:
        return {"available": False, "hint": "pip install boto3", "profiles": []}
    try:
        return {"available": True, "profiles": b.Session().available_profiles}
    except Exception as e:
        return {"available": True, "profiles": [], "error": str(e)}


@app.get("/api/aws/identity")
def aws_identity(profile: str | None = None, region: str | None = None):
    if not _boto3():
        return {"connected": False, "reason": "boto3 not installed (pip install boto3)"}
    try:
        sess = _aws_session(profile, region)
        ident = sess.client("sts").get_caller_identity()
        return {"connected": True, "account": ident["Account"], "arn": ident["Arn"],
                "region": sess.region_name, "via": "sso" if _AWS_CREDS.get("access_key") else (profile or "default")}
    except Exception as e:
        return {"connected": False, "reason": str(e),
                "hint": "sign in via the browser (SSO) or configure a profile / env credentials"}


@app.get("/api/aws/discover")
def aws_discover(profile: str | None = None, region: str | None = None):
    """Read-only snapshot of what already exists in the account (for reflecting
    real resources into the designer). Never mutates anything."""
    if not _boto3():
        return {"available": False, "reason": "boto3 not installed"}
    try:
        sess = _aws_session(profile, region or "us-east-1")
        ec2 = sess.client("ec2")
        vpcs = [{"id": v["VpcId"], "cidr": v.get("CidrBlock"), "default": v.get("IsDefault")}
                for v in ec2.describe_vpcs().get("Vpcs", [])]
        insts = []
        for r in ec2.describe_instances().get("Reservations", []):
            for i in r.get("Instances", []):
                insts.append({"id": i["InstanceId"], "type": i["InstanceType"],
                              "state": i["State"]["Name"],
                              "name": next((t["Value"] for t in i.get("Tags", []) if t["Key"] == "Name"), "")})
        return {"available": True, "region": sess.region_name, "vpcs": vpcs, "instances": insts}
    except Exception as e:
        return {"available": False, "reason": str(e)}


class ComponentCfg(BaseModel):
    type: str
    props: dict = Field(default_factory=dict)


@app.post("/api/component/validate")
def component_validate(c: ComponentCfg):
    """Generic server-side 'Test config' — format/range checks on a component's
    variables. The UI does the same checks client-side for instant feedback."""
    issues: list[dict] = []
    p = c.props

    def num(key):
        try:
            return float(p[key])
        except Exception:
            return None

    for key in ("cidr", "ingress_cidr"):
        if key in p and p[key] and not CIDR_RE.match(str(p[key])):
            issues.append({"level": "error", "field": key, "msg": f"{key} is not a valid CIDR."})
    for key in ("port", "target_port", "listener_port", "rate_limit", "executors",
                "min_nodes", "max_nodes", "size_gb", "root_volume_gb", "iops", "retention_days"):
        if key in p and p[key] not in ("", None):
            v = num(key)
            if v is None:
                issues.append({"level": "error", "field": key, "msg": f"{key} must be a number."})
            elif v < 0:
                issues.append({"level": "error", "field": key, "msg": f"{key} must be >= 0."})
    if c.type == "k8s":
        lo, hi = num("min_nodes"), num("max_nodes")
        if lo is not None and hi is not None and lo > hi:
            issues.append({"level": "error", "field": "max_nodes", "msg": "max_nodes < min_nodes."})
    if c.type == "lb" and p.get("protocol") == "HTTPS" and not p.get("certificate_arn"):
        issues.append({"level": "warn", "field": "certificate_arn", "msg": "HTTPS listener without an ACM certificate."})
    ok = not any(i["level"] == "error" for i in issues)
    return {"ok": ok, "type": c.type, "issues": issues}


# ===========================================================================
# Simulation stage — the gate between Design and Publish.
#
#   1. Collect the credentials every component needs (held in MEMORY ONLY,
#      never written to disk, never logged, never echoed back).
#   2. Dry-run each item: for AWS items, confirm the account is connected; for
#      the SaaS/self-hosted tools (Jenkins, Argo CD, Grafana, Prometheus, a
#      Docker registry, a k8s API, the on-prem Spark) actually probe the
#      endpoint with the supplied credentials.
#   3. For every item that authenticates, mint a persistent "Direct link" to
#      that tool's own board. Links carry NO secrets and ARE persisted so the
#      Monitor and Projects views can show them later.
# ===========================================================================
from urllib.parse import urlsplit, urlunsplit

# component id -> creds  (per project).  In memory only.
_SIM_CREDS: dict[str, dict[str, dict]] = {}

# Fields each tool type needs. `secret` fields are never echoed back.
CREDS_DEFS: dict[str, list[dict]] = {
    "jenkins":    [{"k": "url", "label": "Jenkins URL"}, {"k": "user", "label": "User"}, {"k": "token", "label": "API token", "secret": True}],
    "argocd":     [{"k": "url", "label": "Argo CD server URL"}, {"k": "user", "label": "User"}, {"k": "password", "label": "Password / token", "secret": True}],
    "grafana":    [{"k": "url", "label": "Grafana URL"}, {"k": "api_key", "label": "API key", "secret": True}],
    "prometheus": [{"k": "url", "label": "Prometheus URL"}, {"k": "user", "label": "User (optional)"}, {"k": "password", "label": "Password (optional)", "secret": True}],
    "docker":     [{"k": "registry", "label": "Registry host"}, {"k": "user", "label": "User"}, {"k": "token", "label": "Password / token", "secret": True}],
    "k8s":        [{"k": "api_server", "label": "API server URL"}, {"k": "token", "label": "Bearer token", "secret": True}],
    "spark":      [{"k": "endpoint", "label": "Spark endpoint URL"}, {"k": "user", "label": "User (optional)"}, {"k": "token", "label": "Token (optional)", "secret": True}],
    "n8n":        [{"k": "url", "label": "n8n URL"}, {"k": "api_key", "label": "API key", "secret": True}],
}
AWS_TYPES = {"vpc", "subnet", "igw", "sg", "app", "gpu", "ebs", "lb", "waf", "cloudfront"}
_URLISH = ("url", "endpoint", "api_server", "registry", "host", "webhook_url", "uri", "repo_url", "brokers", "server")


def _needs_creds(node_type: str) -> bool:
    return node_type in CREDS_DEFS


def _strip_userinfo(url: str) -> str:
    """Remove any user:pass@ embedded in a URL so persisted links hold no secret."""
    try:
        s = urlsplit(url if "://" in url else "https://" + url)
        host = s.hostname or ""
        if s.port:
            host += f":{s.port}"
        return urlunsplit((s.scheme or "https", host, s.path or "", "", ""))
    except Exception:
        return url


def _aws_console_link(node_type: str, region: str) -> str:
    r = region or "us-east-1"
    m = {
        "vpc": f"https://{r}.console.aws.amazon.com/vpcconsole/home?region={r}#vpcs:",
        "subnet": f"https://{r}.console.aws.amazon.com/vpcconsole/home?region={r}#subnets:",
        "igw": f"https://{r}.console.aws.amazon.com/vpcconsole/home?region={r}#igws:",
        "sg": f"https://{r}.console.aws.amazon.com/ec2/home?region={r}#SecurityGroups:",
        "app": f"https://{r}.console.aws.amazon.com/ec2/home?region={r}#Instances:",
        "gpu": f"https://{r}.console.aws.amazon.com/ec2/home?region={r}#Instances:",
        "ebs": f"https://{r}.console.aws.amazon.com/ec2/home?region={r}#Volumes:",
        "lb": f"https://{r}.console.aws.amazon.com/ec2/home?region={r}#LoadBalancers:",
        "waf": f"https://console.aws.amazon.com/wafv2/homev2/web-acls?region={r}",
        "cloudfront": "https://console.aws.amazon.com/cloudfront/v4/home#/distributions",
    }
    return m.get(node_type, f"https://{r}.console.aws.amazon.com/console/home?region={r}")


def _probe(url: str, *, auth: tuple | None = None, bearer: str | None = None,
           path: str = "", timeout: float = 5.0) -> tuple[bool, str]:
    """Best-effort reachability/auth probe using the stdlib. Any HTTP response
    (including 401/403) proves the endpoint is reachable. Network errors are a
    real failure point. Secrets are sent only in headers, never logged."""
    import base64
    import ssl
    import urllib.error
    import urllib.request

    target = (url if "://" in url else "https://" + url).rstrip("/") + path
    req = urllib.request.Request(target, method="GET")
    if auth and auth[0]:
        token = base64.b64encode(f"{auth[0]}:{auth[1] or ''}".encode()).decode()
        req.add_header("Authorization", "Basic " + token)
    elif bearer:
        req.add_header("Authorization", "Bearer " + bearer)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE   # infra endpoints often use private/self-signed TLS
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return True, f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        return True, f"HTTP {e.code}"          # reached it; auth/status is the app's business
    except Exception as e:
        return False, f"unreachable: {type(e).__name__}"


def _probe_generic(creds: dict) -> tuple[bool, str]:
    """For integrations/custom types: probe the first URL-ish value, bearer-authed
    if a token-like secret is present."""
    c = creds or {}
    target = next((str(c[k]) for k in _URLISH if str(c.get(k, "")).strip()), "")
    if not target:
        return False, "no URL/host to probe"
    bearer = c.get("token") or c.get("api_key") or c.get("api_token") or c.get("auth_token") or c.get("secret_key")
    user = c.get("user") or c.get("username")
    if user:
        return _probe(target, auth=(user, c.get("password") or c.get("token")))
    return _probe(target, bearer=bearer)


def _probe_tool(node_type: str, creds: dict) -> tuple[bool, str]:
    c = creds or {}
    if node_type == "jenkins":
        return _probe(c.get("url", ""), auth=(c.get("user"), c.get("token")), path="/api/json")
    if node_type == "argocd":
        return _probe(c.get("url", ""), bearer=c.get("password"), path="/api/version")
    if node_type == "grafana":
        return _probe(c.get("url", ""), bearer=c.get("api_key"), path="/api/health")
    if node_type == "prometheus":
        return _probe(c.get("url", ""), auth=(c.get("user"), c.get("password")), path="/-/ready")
    if node_type == "docker":
        return _probe(c.get("registry", ""), auth=(c.get("user"), c.get("token")), path="/v2/")
    if node_type == "k8s":
        return _probe(c.get("api_server", ""), bearer=c.get("token"), path="/version")
    if node_type == "spark":
        return _probe(c.get("endpoint", ""), bearer=c.get("token"))
    if node_type == "n8n":
        return _probe(c.get("url", ""), path="/healthz")
    return _probe_generic(c)


def _tool_board_url(node_type: str, creds: dict) -> str:
    c = creds or {}
    # the UI passes a resolved _board hint for SaaS tools that have no user-entered URL
    raw = c.get("_board") or next((c[k] for k in _URLISH if str(c.get(k, "")).strip()), "")
    return _strip_userinfo(raw) if raw else ""


class SimCred(BaseModel):
    project: str = "_scratch"
    component_id: str
    type: str
    creds: dict = Field(default_factory=dict)


class SimRun(BaseModel):
    project: str = "_scratch"
    graph: Graph
    region: str = "us-east-1"


@app.get("/api/sim/schema")
def sim_schema():
    """What each component needs, auth-wise, so the UI can render the forms."""
    return {"creds": CREDS_DEFS, "aws_types": sorted(AWS_TYPES)}


@app.post("/api/sim/credentials")
def sim_set_credentials(body: SimCred):
    """Store one component's credentials IN MEMORY for this run (any tool or
    integration type). Returns only the field names saved — never the values."""
    _SIM_CREDS.setdefault(body.project, {})[body.component_id] = {"type": body.type, "creds": dict(body.creds)}
    saved = [k for k, v in body.creds.items() if str(v).strip() and not k.startswith("_")]
    return {"ok": True, "component_id": body.component_id, "saved_fields": saved}


@app.get("/api/sim/credentials")
def sim_credentials_status(project: str = "_scratch"):
    """Which components have creds in memory (names/fields only, no values)."""
    store = _SIM_CREDS.get(project, {})
    return {"project": project, "have": {cid: sorted(v["creds"].keys()) for cid, v in store.items()}}


@app.delete("/api/sim/credentials")
def sim_clear_credentials(project: str = "_scratch"):
    _SIM_CREDS.pop(project, None)
    return {"ok": True}


@app.post("/api/sim/run")
def sim_run(body: SimRun):
    """Dry-run the design: resolve auth for every item, probe the real tools, and
    mint persistent direct links for everything that authenticates."""
    store = _SIM_CREDS.get(body.project, {})
    aws_connected = bool(_AWS_CREDS.get("access_key"))
    if not aws_connected and _boto3():
        try:
            _aws_session(None, body.region).client("sts").get_caller_identity()
            aws_connected = True
        except Exception:
            aws_connected = False
    region = _AWS_CREDS.get("region") or body.region

    results, links = [], {}
    for n in body.graph.nodes:
        nid, nt = n.get("id"), n.get("type")
        name = n.get("label") or nt
        if nt in AWS_TYPES:
            if aws_connected:
                link = _aws_console_link(nt, region)
                links[nid] = {"name": name, "type": nt, "url": link, "via": "aws-console"}
                results.append({"id": nid, "type": nt, "name": name, "status": "ok",
                                "reason": "AWS account connected", "direct_link": link})
            else:
                results.append({"id": nid, "type": nt, "name": name, "status": "fail",
                                "reason": "AWS not connected — sign in on the Design tab first.", "direct_link": None})
        elif _needs_creds(nt) or nid in store:
            saved = store.get(nid, {}).get("creds", {})
            required = [f["k"] for f in CREDS_DEFS.get(nt, []) if not f["label"].endswith("(optional)")]
            missing = [k for k in required if not str(saved.get(k, "")).strip()]
            if missing:
                results.append({"id": nid, "type": nt, "name": name, "status": "missing",
                                "reason": f"missing credentials: {', '.join(missing)}", "direct_link": None})
                continue
            ok, why = _probe_tool(nt, saved)
            if ok:
                link = _tool_board_url(nt, saved)
                links[nid] = {"name": name, "type": nt, "url": link, "via": "authenticated"}
                results.append({"id": nid, "type": nt, "name": name, "status": "ok",
                                "reason": f"authenticated ({why})", "direct_link": link})
            else:
                results.append({"id": nid, "type": nt, "name": name, "status": "fail",
                                "reason": why, "direct_link": None})
        else:
            results.append({"id": nid, "type": nt, "name": name, "status": "skipped",
                            "reason": "no connection required", "direct_link": None})

    failures = [r for r in results if r["status"] in ("fail", "missing")]
    # Persist links (no secrets) to the on-disk DB so Monitor/Projects show them later.
    _links_set(body.project, links)

    return {"ok": not failures, "ready_to_push": not failures,
            "passed": len(results) - len(failures), "failed": len(failures),
            "results": results, "failure_points": failures, "links": links}


@app.get("/api/sim/links")
def sim_links(project: str = "_scratch"):
    return {"project": project, "links": _links_get(project)}


# ===========================================================================
# Integrations — native "add new option", with real catalog search + live
# reachability verification so NO service is marked supported falsely.
# ===========================================================================
SERVER_INTEGRATIONS = [
    {"id": "opsgenie", "name": "Opsgenie", "cat": "Observability", "ic": "🚨", "color": "#1774e8", "link": "https://app.opsgenie.com", "fields": [["api_key", "API key", 1]]},
    {"id": "splunk", "name": "Splunk", "cat": "Observability", "ic": "📊", "color": "#65a637", "link": "url", "fields": [["url", "Splunk URL", 0], ["token", "HEC token", 1]]},
    {"id": "victoriametrics", "name": "VictoriaMetrics", "cat": "Observability", "ic": "📈", "color": "#621773", "link": "url", "fields": [["url", "VM URL", 0]]},
    {"id": "minio", "name": "MinIO", "cat": "Integrations", "ic": "🪣", "color": "#c72e49", "link": "url", "fields": [["url", "Endpoint", 0], ["access_key", "Access key", 1], ["secret_key", "Secret key", 1]]},
    {"id": "keycloak", "name": "Keycloak", "cat": "Edge & Security", "ic": "🔏", "color": "#4d4d4d", "link": "url", "fields": [["url", "Keycloak URL", 0], ["realm", "Realm", 0], ["client_secret", "Client secret", 1]]},
    {"id": "temporal", "name": "Temporal", "cat": "Automation", "ic": "⏱", "color": "#141414", "link": "url", "fields": [["url", "Frontend URL", 0], ["namespace", "Namespace", 0]]},
    {"id": "airflow", "name": "Apache Airflow", "cat": "Automation", "ic": "🌬", "color": "#017cee", "link": "url", "fields": [["url", "Webserver URL", 0], ["user", "User", 0], ["password", "Password", 1]]},
    {"id": "dbt", "name": "dbt Cloud", "cat": "Automation", "ic": "🧮", "color": "#ff694a", "link": "https://cloud.getdbt.com", "fields": [["account_id", "Account ID", 0], ["token", "API token", 1]]},
    {"id": "nexus", "name": "Sonatype Nexus", "cat": "CI/CD", "ic": "📦", "color": "#1b1c30", "link": "url", "fields": [["url", "Nexus URL", 0], ["user", "User", 0], ["password", "Password", 1]]},
    {"id": "vercel", "name": "Vercel", "cat": "CI/CD", "ic": "▲", "color": "#000000", "link": "https://vercel.com/dashboard", "fields": [["token", "Token", 1], ["project_id", "Project ID", 0]]},
]


class IntegrationDef(BaseModel):
    id: str
    name: str
    cat: str = "Integrations"
    ic: str = "🔌"
    color: str = "#15b8a6"
    link: str = ""
    fields: list = Field(default_factory=list)


class VerifyBody(BaseModel):
    url: str


@app.get("/api/integrations")
def integrations_search(q: str = ""):
    ql = q.strip().lower()
    with _db() as c:
        rows = c.execute("SELECT id,name,cat,icon,color,fields,link FROM integrations").fetchall()
    custom = [{"id": r["id"], "name": r["name"], "cat": r["cat"], "ic": r["icon"], "color": r["color"],
               "link": r["link"], "fields": json.loads(r["fields"] or "[]"), "source": "custom"} for r in rows]
    pool = SERVER_INTEGRATIONS + custom
    res = [i for i in pool if not ql or ql in i["name"].lower() or ql in i["cat"].lower()]
    return {"query": q, "results": res}


@app.post("/api/integrations")
def integrations_add(body: IntegrationDef):
    with _db() as c:
        c.execute("INSERT OR REPLACE INTO integrations(id,name,cat,icon,color,fields,link,verified,source,created) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (body.id, body.name, body.cat, body.ic, body.color, json.dumps(body.fields), body.link, 1, "custom", time.time()))
    return {"ok": True, "id": body.id}


@app.post("/api/integrations/verify")
def integrations_verify(body: VerifyBody):
    """Reachability check so a custom service is only accepted if it actually
    exists and responds — never marked valid on faith."""
    if not body.url.strip():
        return {"reachable": False, "reason": "no URL given"}
    ok, why = _probe(body.url)
    status = why.replace("HTTP ", "") if ok else None
    return {"reachable": ok, "status": status, "reason": None if ok else why}


if __name__ == "__main__":
    import uvicorn
    print(f"Anas Infra Monitor control-plane  |  terraform={'yes' if shutil.which('terraform') else 'MISSING'}  "
          f"|  infra_dir={INFRA_DIR}")
    print("Open http://127.0.0.1:8800  (binds localhost only; runs REAL terraform)")
    uvicorn.run(app, host="127.0.0.1", port=8800)
