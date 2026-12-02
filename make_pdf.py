#!/usr/bin/env python3
"""Generate the Pharmacy AI Agent status + next-steps PDF."""
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, HRFlowable, ListFlowable, ListItem)

OUT = "Pharmacy-AI-Agent_Status_and_Next-Steps.pdf"

ACCENT = colors.HexColor("#0B7A75")
DARK = colors.HexColor("#14323B")
MUTE = colors.HexColor("#5B6B70")
LIGHT = colors.HexColor("#EAF3F2")
AMBER = colors.HexColor("#B7791F")

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Title"], textColor=DARK, fontSize=22,
                    spaceAfter=2, leading=26)
SUB = ParagraphStyle("SUB", parent=ss["Normal"], textColor=MUTE, fontSize=10,
                     spaceAfter=10)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=ACCENT, fontSize=13.5,
                    spaceBefore=12, spaceAfter=4, leading=16)
H3 = ParagraphStyle("H3", parent=ss["Heading3"], textColor=DARK, fontSize=11,
                    spaceBefore=6, spaceAfter=2)
BODY = ParagraphStyle("BODY", parent=ss["Normal"], fontSize=9.6, leading=13.5,
                      textColor=colors.HexColor("#22313A"))
BULLET = ParagraphStyle("BULLET", parent=BODY, leftIndent=2, spaceAfter=2)
NOTE = ParagraphStyle("NOTE", parent=BODY, textColor=AMBER, fontSize=9.4)

def P(t, s=BODY): return Paragraph(t, s)

def bullets(items, style=BULLET):
    return ListFlowable(
        [ListItem(P(i, style), leftIndent=10, value="•") for i in items],
        bulletType="bullet", bulletColor=ACCENT, bulletFontSize=8,
        leftIndent=12, spaceBefore=1, spaceAfter=4)

story = []

# ---- Header ----
story.append(P("Pharmacy AI Agent", H1))
story.append(P("Project status &amp; next steps &nbsp;|&nbsp; prepared 2026-11-11 &nbsp;|&nbsp; "
               "repo: github.com/Felix1Catus/pharmacy-ai-agent", SUB))
story.append(HRFlowable(width="100%", thickness=1, color=LIGHT, spaceAfter=8))

# ---- Status banner ----
banner = Table([[P("<b>SERVER OFFLINE.</b> The Vultr GPU host (45.76.254.255) is down, so all "
                   "live/SSH work is paused. This document reflects the last known state from the "
                   "project memory and session transcripts — nothing below was re-verified against "
                   "a running server.", NOTE)]],
               colWidths=[170*mm])
banner.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#FDF6E7")),
    ("BOX", (0,0), (-1,-1), 0.8, AMBER),
    ("LEFTPADDING", (0,0), (-1,-1), 8), ("RIGHTPADDING", (0,0), (-1,-1), 8),
    ("TOPPADDING", (0,0), (-1,-1), 6), ("BOTTOMPADDING", (0,0), (-1,-1), 6)]))
story.append(banner)
story.append(Spacer(1, 8))

# ---- Where we stand ----
story.append(P("Where the project stands", H2))
story.append(P(
    "A working Arabic/Gulf-dialect <b>voice-and-chat pharmacy agent</b> built on Odoo, with a local "
    "LLM, speech-to-text and text-to-speech all running on a 2×GPU box, plus a WhatsApp channel and a "
    "browser voice interface with a lip-syncing 3D avatar. The core product is functional end-to-end; "
    "the most recent work shifted toward <b>evaluation and model distillation</b> to make the agent "
    "cheaper/faster and measurable.", BODY))

# ---- Achieved ----
story.append(P("What has been achieved", H2))

story.append(P("Infrastructure &amp; migration", H3))
story.append(bullets([
    "Full stack migrated (2026-10-22) to the primary <b>Vultr GPU server 45.76.254.255</b> "
    "(12 vCPU / 117 GB / 2× NVIDIA A16 16 GB, Ubuntu 24.04). Odoo DB + filestore moved via pg_dump + volume tar.",
    "Old CPU box (155.138.193.148, 4 vCPU/16 GB) slated for decommission.",
    "Services run under systemd: <b>Odoo 18 + Postgres 16</b> (:8069, Docker), test chat (:8090), "
    "<b>Caddy</b> HTTPS (:8443, self-signed) fronting the voice/mic UI.",
]))

story.append(P("AI pipeline", H3))
story.append(bullets([
    "<b>LLM:</b> Ollama serving <b>Qwen3-4B</b> (Q4_K_M) on GPU, ~46 tok/s.",
    "<b>TTS (voice out):</b> <b>NAMAA</b> Arabic engine (fp32 T3 + bf16 vocoder) pinned to GPU0; "
    "fixed replies prewarmed/cached for instant read-back, novel replies chunked at ~RTF 1.",
    "<b>ASR (voice in):</b> faster-whisper on CUDA fp16, pinned to GPU1. A <b>Gulf-dialect LoRA "
    "fine-tune of whisper-large-v3</b> was trained — held-out A/B improved WER from <b>42.8% → 12.8%</b> "
    "(gain is dialect-specific; still needs real-voice validation).",
    "Catalogue-aware ASR: Odoo brand names used as hotwords + phonetic post-correction of product names.",
]))

story.append(P("Product surfaces", H3))
story.append(bullets([
    "<b>WhatsApp channel</b> wired into the agent.",
    "<b>Live voice web interface</b> (committed 2026-11-09, <font face='Courier'>b17d493</font>) at "
    "<font face='Courier'>/voice</font>: tap-to-call, automatic send on silence (VAD), <b>barge-in</b> "
    "(talk over the agent to interrupt), a <b>3D doctor avatar</b> that lip-syncs the reply, and order-wizard "
    "options shown as tappable buttons. Echo cancellation enabled.",
]))

story.append(P("Evaluation &amp; distillation (most recent)", H3))
story.append(bullets([
    "An <b>eval harness</b> is in progress on a bench checkout (<font face='Courier'>evals/runners/agent_eval.py</font>), "
    "alongside changes to <font face='Courier'>agent/guards.py</font> and webchat server.",
    "A <b>distillation effort</b> (\"Claude as teacher\") was scoped to train a smaller/cheaper model; "
    "<b>PR #1</b> was opened from that line of work.",
]))

# ---- Next steps ----
story.append(P("Next steps", H2))
story.append(P("Blocked until the server is back online:", H3))
story.append(bullets([
    "Bring the Vultr GPU host back up and confirm all services (Odoo, webchat :8090, Caddy :8443, "
    "Ollama, NAMAA TTS, ASR) start cleanly.",
    "<b>Validate the voice interface on a real device</b> — tune VAD silence cutoff (currently 0.75s), "
    "speech threshold, and barge-in sensitivity against real noise/accent/volume.",
    "<b>Validate the ASR fine-tune on real voice</b> (not just the held-out NAMAA set) before trusting the WER gain.",
]))
story.append(P("Release / ops hygiene:", H3))
story.append(bullets([
    "Commit <font face='Courier'>b17d493</font> is <b>unpushed</b> (per standing \"don't push yet\" policy) — "
    "push once approved.",
    "<b>Set up GitHub push auth on the GPU box</b> (gh / deploy key) <b>before the old 155 box is destroyed</b> — "
    "it is currently the only push path (via git bundle).",
    "Finish decommissioning the old box: stop its services, then destroy the instance.",
    "<b>apt is broken on the GPU box</b> (pre-existing kernel / mlnx-ofed DKMS) — when re-provisioning via "
    "<font face='Courier'>scripts/bootstrap_server.sh</font>, neutralize its apt step (runtime deps already installed).",
]))
story.append(P("Product / model roadmap:", H3))
story.append(bullets([
    "Land the <b>eval harness</b> and get baseline numbers for the agent (accuracy, guardrails, latency).",
    "Advance the <b>distillation pilot</b> — resolve PR #1 and the <font face='Courier'>distill.py</font> "
    "pipeline (last run failed on a 401 bearer-token; needs a valid login token).",
    "Swap the stylized 3D avatar for a rigged realistic model (optional, later).",
    "Tune echo cancellation for loud-speaker setups to avoid false barge-in triggers.",
]))

# ---- Reference table ----
story.append(P("Infrastructure reference", H2))
ref = [
    ["Item", "Value"],
    ["Primary server", "45.76.254.255 (Vultr, 12 vCPU / 117 GB / 2× A16, Ubuntu 24.04)"],
    ["Old server", "155.138.193.148 (decommissioning)"],
    ["Repo", "/home/pharmacy-ai-agent  •  github.com/Felix1Catus/pharmacy-ai-agent"],
    ["LLM", "Ollama Qwen3-4B Q4_K_M (GPU, ~46 tok/s)"],
    ["TTS", "NAMAA (GPU0), cache at results/tts_cache"],
    ["ASR", "faster-whisper large-v3 + Gulf LoRA at /opt/asr-ft/ct2 (GPU1)"],
    ["Ports", "Odoo 8069 • webchat 8090 • Caddy HTTPS 8443 • Ollama 11434 • TTS 8095"],
    ["Voice UI", "https://45.76.254.255:8443/voice (webchat login, self-signed cert)"],
    ["Latest commit", "b17d493 — live voice interface (unpushed)"],
]
t = Table(ref, colWidths=[34*mm, 136*mm])
t.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), ACCENT),
    ("TEXTCOLOR", (0,0), (-1,0), colors.white),
    ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
    ("FONTSIZE", (0,0), (-1,-1), 8.3),
    ("FONTNAME", (0,1), (0,-1), "Helvetica-Bold"),
    ("TEXTCOLOR", (0,1), (0,-1), DARK),
    ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]),
    ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#CDE0DE")),
    ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ("LEFTPADDING", (0,0), (-1,-1), 6), ("RIGHTPADDING", (0,0), (-1,-1), 6),
    ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4)]))
story.append(t)
story.append(Spacer(1, 8))
story.append(P("Source: project memory files and CCD session transcripts (latest activity 2026-11-11). "
               "Not re-verified against the live server.", SUB))

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20*mm, rightMargin=20*mm,
                        topMargin=16*mm, bottomMargin=14*mm,
                        title="Pharmacy AI Agent — Status and Next Steps")
doc.build(story)
print("WROTE", OUT)
