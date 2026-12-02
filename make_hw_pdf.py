#!/usr/bin/env python3
"""Pharmacy AI Agent — hardware tier table PDF for Anas (IT Manager)."""
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, HRFlowable, PageBreak)

OUT = "Pharmacy-AI_Hardware-Options_for-Anas.pdf"
ACCENT = colors.HexColor("#0B7A75")
DARK = colors.HexColor("#14323B")
MUTE = colors.HexColor("#5B6B70")
LIGHT = colors.HexColor("#EAF3F2")
REC = colors.HexColor("#FCF3D9")

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Title"], textColor=DARK, fontSize=19, spaceAfter=2, leading=22)
SUB = ParagraphStyle("SUB", parent=ss["Normal"], textColor=MUTE, fontSize=9.5, spaceAfter=8)
CELL = ParagraphStyle("CELL", parent=ss["Normal"], fontSize=8.2, leading=10, textColor=colors.HexColor("#22313A"))
CELLB = ParagraphStyle("CELLB", parent=CELL, fontName="Helvetica-Bold")
HEAD = ParagraphStyle("HEAD", parent=ss["Normal"], fontSize=8.4, leading=10, textColor=colors.white, fontName="Helvetica-Bold")
NOTE = ParagraphStyle("NOTE", parent=ss["Normal"], fontSize=7.8, leading=10.5, textColor=MUTE)

def P(t, s=CELL): return Paragraph(t, s)

story = []
story.append(P("Pharmacy AI Agent — On-Prem Hardware Options", H1))
story.append(P("Prepared for: <b>Anas — IT Manager</b> &nbsp;|&nbsp; Reference &nbsp;|&nbsp; 2026-12-02 &nbsp;|&nbsp; "
               "Workload: 8B voice agent (ASR + LLM + TTS + Odoo) on one machine", SUB))
story.append(HRFlowable(width="100%", thickness=1, color=LIGHT, spaceAfter=8))

header = ["Tier", "GPU", "Supporting specs", "~Concurrent\nvoice", "USD", "Saudi (SAR)", "Egypt (EGP)"]
rows = [
    ["Maxed", "2× RTX PRO 6000 Blackwell 96 GB (192 GB)", "TR PRO 32c, 512 GB ECC, Gen5 NVMe", "~80–120+", "~$26,300", "~98,600", "~1.29M"],
    ["High", "1× RTX PRO 6000 Blackwell 96 GB", "24c, 256 GB ECC, 2× 4 TB NVMe", "~50–80", "~$14,500", "~54,400", "~710k"],
    ["Mid", "1× RTX 6000 Ada 48 GB", "Ryzen 9, 128 GB, 2× 2 TB NVMe", "~40–60", "~$10,000", "~37,500", "~490k"],
    ["Value  (Recommended\nfor 400 users)", "1× RTX 5090 32 GB", "Ryzen 9 9950X, 128 GB DDR5, 2× 2 TB NVMe", "~35–55", "~$5,800", "~21,750", "~284k"],
    ["Floor (limit)", "1× RTX 4090 24 GB  (or DGX Spark $3,999)", "Ryzen 7, 64 GB, 2 TB NVMe", "~20–35", "~$3,600", "~13,500", "~176k"],
]

data = [[P(h, HEAD) for h in header]]
for r in rows:
    data.append([P(r[0], CELLB), P(r[1], CELL), P(r[2], CELL), P(r[3], CELL),
                 P(r[4], CELLB), P(r[5], CELL), P(r[6], CELL)])

t = Table(data, colWidths=[30*mm, 58*mm, 54*mm, 20*mm, 22*mm, 24*mm, 24*mm], repeatRows=1)
ts = [
    ("BACKGROUND", (0,0), (-1,0), ACCENT),
    ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]),
    ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#CDE0DE")),
    ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ("LEFTPADDING", (0,0), (-1,-1), 5), ("RIGHTPADDING", (0,0), (-1,-1), 5),
    ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5),
    ("BACKGROUND", (0,4), (-1,4), REC),  # highlight Value row
]
t.setStyle(TableStyle(ts))
story.append(t)
story.append(Spacer(1, 8))

story.append(P("<b>Concurrent voice</b> = simultaneous live voice sessions; each corporate client of ~200–400 users "
               "is assumed at ~10% peak concurrency. The <b>Value tier (RTX 5090)</b> comfortably covers one 400-user "
               "deployment; step higher only to pack more clients per box. TTS throughput (not the 8B LLM) is usually the "
               "real concurrency limiter — benchmark it before final purchase.", NOTE))
story.append(Spacer(1, 4))
story.append(P("<b>Pricing:</b> street estimates, hardware only (no assembly/warranty/import handling). "
               "FX: SAR ≈ 3.75/USD (pegged); EGP ≈ 49/USD (volatile). Egypt figures are <b>FX-only</b> — add ~14% VAT + "
               "import duties, realistically <b>+20–40% landed</b>. Confirm with a local vendor "
               "(Saudi: Jarir / NVIDIA-AMD partners; Egypt: authorized distributor import) before ordering.", NOTE))

# ---------- PAGE 2: Turnkey prebuilt / DGX equivalents ----------
story.append(PageBreak())
story.append(P("Turnkey Prebuilt &amp; DGX Equivalents", H1))
story.append(P("Prefer not to self-build? Same GPUs, vendor-assembled with warranty &amp; support &nbsp;|&nbsp; "
               "for Anas — IT Manager &nbsp;|&nbsp; 2026-12-02", SUB))
story.append(HRFlowable(width="100%", thickness=1, color=LIGHT, spaceAfter=8))

verdict = Table([[P("<b>Verdict:</b> Yes for RTX workstations — turnkey boxes match each tier's <b>performance</b> "
                    "(identical GPUs) at ~<b>+10–20%</b> over the component price on page 1, in exchange for assembly, "
                    "warranty and support. <b>DGX-branded</b> hardware only fits this price range at the <b>Floor tier "
                    "(DGX Spark, ~$4k)</b>, and with lower voice concurrency (273 GB/s bandwidth). NVIDIA's larger DGX "
                    "systems (Station GB300, DGX H200/B200) start ~$70k+ — outside these tiers.", NOTE)]],
                colWidths=[266*mm])
verdict.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,-1), REC),
    ("BOX", (0,0), (-1,-1), 0.6, colors.HexColor("#C9A227")),
    ("LEFTPADDING", (0,0), (-1,-1), 8), ("RIGHTPADDING", (0,0), (-1,-1), 8),
    ("TOPPADDING", (0,0), (-1,-1), 6), ("BOTTOMPADDING", (0,0), (-1,-1), 6)]))
story.append(verdict)
story.append(Spacer(1, 8))

header2 = ["Tier", "Turnkey prebuilt box (vendor / product line)", "~Concurrent\nvoice", "USD", "Saudi (SAR)", "Egypt (EGP)"]
rows2 = [
    ["Maxed", "Lambda / BIZON / Exxact — 2× RTX PRO 6000 Blackwell workstation", "~80–120+", "~$30,000", "~112,500", "~1.47M"],
    ["High", "Puget / BIZON — 1× RTX PRO 6000 Blackwell workstation", "~50–80", "~$17,000", "~63,750", "~833k"],
    ["Mid", "Lambda Vector / Puget — 1× RTX 6000 Ada 48 GB workstation", "~40–60", "~$12,000", "~45,000", "~588k"],
    ["Value  (Recommended\nfor 400 users)", "BIZON / Puget — 1× RTX 5090 32 GB workstation", "~35–55", "~$7,200", "~27,000", "~353k"],
    ["Floor (limit)", "NVIDIA DGX Spark 128 GB — turnkey (only DGX in range)", "~15–25", "~$3,999", "~15,000", "~196k"],
]
data2 = [[P(h, HEAD) for h in header2]]
for r in rows2:
    data2.append([P(r[0], CELLB), P(r[1], CELL), P(r[2], CELL), P(r[3], CELLB), P(r[4], CELL), P(r[5], CELL)])
t2 = Table(data2, colWidths=[30*mm, 98*mm, 22*mm, 24*mm, 26*mm, 26*mm], repeatRows=1)
t2.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), ACCENT),
    ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]),
    ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#CDE0DE")),
    ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ("LEFTPADDING", (0,0), (-1,-1), 5), ("RIGHTPADDING", (0,0), (-1,-1), 5),
    ("TOPPADDING", (0,0), (-1,-1), 5), ("BOTTOMPADDING", (0,0), (-1,-1), 5),
    ("BACKGROUND", (0,4), (-1,4), REC),
]))
story.append(t2)
story.append(Spacer(1, 8))
story.append(P("<b>Note:</b> prebuilt vendors (Lambda, Puget Systems, BIZON, Exxact, Supermicro) are US-based; for Saudi/Egypt "
               "either import the unit (duties + shipping on top) or have a <b>local system integrator</b> build the same "
               "spec — often cheaper than importing turnkey. DGX Spark ships via NVIDIA partners. Performance per tier is "
               "identical to page 1 (same GPUs); only price and warranty differ.", NOTE))
story.append(Spacer(1, 4))
story.append(P("Pricing: street estimates, box only. FX: SAR ≈ 3.75/USD (pegged); EGP ≈ 49/USD (volatile, FX-only — "
               "add ~14% VAT + import duties, realistically +20–40% landed). Confirm with the vendor/integrator before ordering.", NOTE))

doc = SimpleDocTemplate(OUT, pagesize=landscape(A4), leftMargin=14*mm, rightMargin=14*mm,
                        topMargin=13*mm, bottomMargin=12*mm,
                        title="Pharmacy AI Agent - Hardware Options (for Anas, IT Manager)")
doc.build(story)
print("WROTE", OUT)
