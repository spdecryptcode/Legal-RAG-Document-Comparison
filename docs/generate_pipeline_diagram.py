#!/usr/bin/env python3
"""Generate a comprehensive production workflow diagram for Legal RAG."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import matplotlib.patheffects as pe

fig, ax = plt.subplots(1, 1, figsize=(36, 28))
ax.set_xlim(0, 36)
ax.set_ylim(0, 28)
ax.axis("off")
fig.patch.set_facecolor("#0a0e1a")

# ── Palette ────────────────────────────────────────────────────────────────
P = {
    "bg": "#0a0e1a", "panel": "#111827", "panel_bdr": "#1e293b",
    "white": "#f1f5f9", "muted": "#64748b", "dim": "#334155",
    "blue": "#3b82f6", "indigo": "#6366f1", "violet": "#8b5cf6",
    "purple": "#a855f7", "pink": "#ec4899", "rose": "#f43f5e",
    "orange": "#f97316", "amber": "#f59e0b", "yellow": "#eab308",
    "lime": "#84cc16", "green": "#22c55e", "emerald": "#10b981",
    "teal": "#14b8a6", "cyan": "#06b6d4", "sky": "#0ea5e9",
    "slate": "#475569",
}

# ── Helpers ────────────────────────────────────────────────────────────────
def panel(x, y, w, h, title, title_color="#94a3b8"):
    b = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.2",
        facecolor=P["panel"], edgecolor=P["panel_bdr"], linewidth=1.5, alpha=0.7, zorder=1)
    ax.add_patch(b)
    ax.text(x + 0.4, y + h - 0.35, title, fontsize=10, fontweight="bold",
            color=title_color, zorder=6, fontstyle="italic",
            path_effects=[pe.withStroke(linewidth=2, foreground=P["panel"])])

def box(x, y, w, h, color, label, lines, icon="", label_size=10.5, line_size=7.8, alpha=0.92):
    b = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.12",
        facecolor=color, edgecolor="#ffffff30", linewidth=1.2, alpha=alpha, zorder=3)
    ax.add_patch(b)
    full_label = f"{icon}  {label}" if icon else label
    ax.text(x + w/2, y + h*0.65, full_label, ha="center", va="center",
            fontsize=label_size, fontweight="bold", color="white", zorder=4)
    for i, ln in enumerate(lines):
        ax.text(x + w/2, y + h*0.32 - i*(h*0.17), ln, ha="center", va="center",
                fontsize=line_size, color="#e2e8f0", zorder=4, fontstyle="italic")

def sm_box(x, y, w, h, color, label, detail="", label_size=9, detail_size=7):
    b = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08",
        facecolor=color, edgecolor="#ffffff20", linewidth=1, alpha=0.88, zorder=3)
    ax.add_patch(b)
    ax.text(x + w/2, y + h*0.62, label, ha="center", va="center",
            fontsize=label_size, fontweight="bold", color="white", zorder=4)
    if detail:
        ax.text(x + w/2, y + h*0.25, detail, ha="center", va="center",
                fontsize=detail_size, color="#cbd5e1", zorder=4)

def arr(x1, y1, x2, y2, color="#64748b", lw=2.0):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="->", color=color, lw=lw), zorder=2)

def darr(x1, y1, x2, y2, color="#475569", lw=1.3):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="->", color=color, lw=lw, linestyle="dashed"), zorder=2)

# ═══════════════════════════════════════════════════════════════════════════
# TITLE
# ═══════════════════════════════════════════════════════════════════════════
ax.text(18, 27.4, "LEGAL RAG  --  Production Architecture & Pipeline",
        ha="center", fontsize=24, fontweight="bold", color=P["white"], zorder=6)
ax.text(18, 26.85, "Contract Ingestion  |  Semantic Retrieval  |  AI Comparison  |  LLM Redlining  |  Export  |  CI/CD",
        ha="center", fontsize=11, color=P["muted"], zorder=6)

# ═══════════════════════════════════════════════════════════════════════════
# PANEL 1: INGESTION PIPELINE
# ═══════════════════════════════════════════════════════════════════════════
panel(0.4, 22.2, 24.5, 4.2, "INGESTION PIPELINE", P["sky"])

bw, bh = 3.6, 2.0
iy = 22.7

box(0.8, iy, bw, bh, P["blue"], "UPLOAD", ["PDF / DOCX via REST API", "Multipart form upload"])
box(5.2, iy, bw, bh, P["indigo"], "STORE FILE", ["MinIO S3-compat bucket", "Versioned object storage"])
box(9.6, iy, bw, bh, P["violet"], "EXTRACT TEXT", ["PyPDF2 (PDF pages)", "python-docx (DOCX paras)"])
box(14.0, iy, bw, bh, P["purple"], "SEGMENT", ["Unified heading-regex splitter", "Clause type classification"])
box(18.4, iy, bw, bh, P["pink"], "EMBED", ["BAAI/bge-large-en-v1.5", "1024d dense + TF sparse"])
box(22.8, iy, 1.8, bh, P["rose"], "INDEX", ["Qdrant +", "Postgres"], label_size=9.5, line_size=7)

for sx, dx in [(4.4, 5.2), (8.8, 9.6), (13.2, 14.0), (17.6, 18.4), (22.0, 22.8)]:
    arr(sx, iy + bh/2, dx, iy + bh/2, color="#94a3b8", lw=2.8)

# ═══════════════════════════════════════════════════════════════════════════
# PANEL 2: ANALYSIS & REDLINE PIPELINE
# ═══════════════════════════════════════════════════════════════════════════
panel(0.4, 17.0, 35.2, 4.8, "ANALYSIS & REDLINE PIPELINE", P["orange"])

ay = 17.8
aw, ah = 4.0, 2.2

box(0.8, ay, aw, ah, P["cyan"], "SEMANTIC SEARCH", ["Hybrid: Dense + Sparse + SQL", "RRF fusion + MMR diversity", "find_similar() retrieval"])
box(5.5, ay, aw, ah, P["orange"], "COMPARE", ["Clause-pair matching by type", "Cosine similarity scoring", "risk_keywords.yaml scan"])
box(10.2, ay, aw, ah, P["pink"], "CONTENT GUARD", ["Duplicate detection (>=95%)", "Hash + SequenceMatcher", "Short-circuits identical docs"])
box(14.9, ay, aw, ah, P["purple"], "PRECEDENT RAG", ["Qdrant: similar from corpus", "Exclude current 2 contracts", "Top-2 per clause pair"])
box(19.6, ay, aw+0.4, ah, P["amber"], "LLM REDLINE", ["Ollama -> llama3.2:latest", "Batches of 3 pairs + precedent", "Chain-of-thought analysis"])
box(24.7, ay, aw, ah, P["emerald"], "RISK ASSESS", ["22 clause types, 600+ keywords", "4-tier global risk indicators", "Missing clause detection"])
box(29.4, ay, aw+0.5, ah, P["green"], "EXPORT", ["DOCX (track changes)", "HTML redline view", "PDF / JSON download"])

for sx, dx in [(4.8, 5.5), (9.5, 10.2), (14.2, 14.9), (18.9, 19.6), (24.0, 24.7), (28.7, 29.4)]:
    arr(sx, ay + ah/2, dx, ay + ah/2, color="#94a3b8", lw=2.8)

# ═══════════════════════════════════════════════════════════════════════════
# PANEL 3: INFRASTRUCTURE
# ═══════════════════════════════════════════════════════════════════════════
panel(0.4, 11.8, 24.5, 4.8, "INFRASTRUCTURE (Docker Compose)", P["teal"])

iy2 = 13.2
iw2, ih2 = 4.2, 1.6

box(1.0, iy2, iw2, ih2, "#1d4ed8", "PostgreSQL 16", ["Port 5434 -> 5432", "Contracts / Clauses / Users"], label_size=9.5, line_size=7.5)
box(5.8, iy2, iw2, ih2, "#7c3aed", "Qdrant v1.12", ["Port 6333 / 6334 (gRPC)", "Dense + Sparse vectors"], label_size=9.5, line_size=7.5)
box(10.6, iy2, iw2, ih2, "#0891b2", "MinIO", ["Port 9000 (API) / 9001 (UI)", "S3-compat object storage"], label_size=9.5, line_size=7.5)
box(15.4, iy2, iw2, ih2, "#dc2626", "Redis", ["Port 6379", "Cache + Celery broker"], label_size=9.5, line_size=7.5)
box(20.2, iy2, iw2, ih2, "#ca8a04", "Ollama", ["Port 11434", "llama3.2:latest (3B)"], label_size=9.5, line_size=7.5)

iy3 = 12.0
iw3, ih3 = 3.6, 1.0
sm_box(1.0, iy3, iw3, ih3, P["dim"], "Nginx", "Reverse proxy + TLS")
sm_box(5.0, iy3, iw3, ih3, P["dim"], "Celery Worker", "Async task queue")
sm_box(9.0, iy3, iw3, ih3, P["dim"], "Prometheus", "Metrics scraping")
sm_box(13.0, iy3, iw3, ih3, P["dim"], "Grafana", "Dashboards & alerts")
sm_box(17.0, iy3, iw3, ih3, P["dim"], "Alembic", "DB migrations")
sm_box(21.0, iy3, iw3, ih3, P["dim"], "Flower", "Celery monitoring")

# ═══════════════════════════════════════════════════════════════════════════
# PANEL 4: APPLICATION LAYER
# ═══════════════════════════════════════════════════════════════════════════
panel(0.4, 8.0, 35.2, 3.4, "APPLICATION LAYER", P["emerald"])

ay2 = 8.4
aw2, ah2 = 5.0, 2.2

box(0.8, ay2, aw2, ah2, "#0891b2", "FRONTEND", ["React 18 + TypeScript + Vite 6", "TanStack React Query", "Tailwind CSS + Radix UI"])
box(6.5, ay2, aw2, ah2, "#059669", "FASTAPI BACKEND", ["Python 3.13 + Async/Await", "SQLAlchemy 2.0 + asyncpg", "Pydantic v2 + JWT (HS256)"])
box(12.2, ay2, aw2, ah2, "#7c3aed", "EMBEDDING ENGINE", ["BAAI/bge-large-en-v1.5", "SentenceTransformers", "Apple MPS acceleration"])
box(17.9, ay2, aw2+1.5, ah2, "#b45309", "LLM SERVICE", ["Ollama OpenAI-compat API", "llama3.2 (3B) local inference", "JSON structured output"])
box(25.1, ay2, aw2+1.5, ah2, P["slate"], "CONFIGURATION", ["risk_keywords.yaml (22 types, 600+ kw)", "Similarity thresholds per clause type", "Global risk tiers: critical/high/med/low"])

arr(5.8, ay2 + ah2/2, 6.5, ay2 + ah2/2, color=P["cyan"], lw=2.5)
arr(11.5, ay2 + ah2/2, 12.2, ay2 + ah2/2, color="#94a3b8", lw=2)
arr(17.2, ay2 + ah2/2, 17.9, ay2 + ah2/2, color="#94a3b8", lw=2)

# ═══════════════════════════════════════════════════════════════════════════
# PANEL 5: CI/CD PIPELINE
# ═══════════════════════════════════════════════════════════════════════════
panel(0.4, 2.8, 35.2, 4.8, "CI/CD PIPELINE & DEPLOYMENT", P["lime"])

cy = 4.4
cw, ch = 3.8, 2.0

box(0.8, cy, cw, ch, P["slate"], "GIT PUSH", ["GitHub / GitLab", "Feature branch -> PR"])
box(5.2, cy, cw, ch, P["blue"], "LINT & TEST", ["pytest + ruff + mypy", "Unit / Integration tests"])
box(9.6, cy, cw, ch, P["indigo"], "DOCKER BUILD", ["Dockerfile.api (backend)", "Dockerfile.ui (frontend)"])
box(14.0, cy, cw, ch, P["violet"], "IMAGE PUSH", ["ECR / Docker Hub", "Tag: SHA + semver"])
box(18.4, cy, cw, ch, P["purple"], "TERRAFORM", ["EC2 + VPC + SG", "RDS + ElastiCache + S3"])
box(22.8, cy, cw, ch, P["pink"], "DEPLOY", ["docker compose pull", "Rolling restart + Health check"])
box(27.2, cy, cw+0.8, ch, P["emerald"], "MONITOR", ["Prometheus metrics scrape", "Grafana dashboards + alerts"])
box(31.8, cy, cw-0.4, ch, P["amber"], "BACKUP", ["pg_dump cron", "Qdrant snapshots"])

for sx, dx in [(4.6, 5.2), (9.0, 9.6), (13.4, 14.0), (17.8, 18.4), (22.2, 22.8), (26.6, 27.2), (31.0, 31.8)]:
    arr(sx, cy + ch/2, dx, cy + ch/2, color="#84cc16", lw=2.5)

cy2 = 3.1
sm_box(0.8, cy2, 4.5, 0.9, "#1e3a5f", "docker-compose.yml", "Production: all services")
sm_box(5.8, cy2, 4.5, 0.9, "#1e3a5f", "docker-compose.dev.yml", "Dev: infra only (no app)")
sm_box(11.3, cy2, 4.5, 0.9, "#1e3a5f", "Dockerfile.api", "Python 3.13-slim + uvicorn")
sm_box(16.8, cy2, 4.5, 0.9, "#1e3a5f", "Dockerfile.ui", "Node 20 + nginx serve")
sm_box(22.3, cy2, 4.5, 0.9, "#1e3a5f", "user_data.sh", "EC2 bootstrap + cloud-init")
sm_box(27.8, cy2, 4.5, 0.9, "#1e3a5f", "Terraform (infra/)", "ec2.tf + main.tf + variables.tf")

# ═══════════════════════════════════════════════════════════════════════════
# PANEL 6: DATA FLOW (right sidebar)
# ═══════════════════════════════════════════════════════════════════════════
panel(25.3, 11.8, 10.3, 4.8, "DATA FLOW", P["rose"])

df_y = 14.8
sm_box(25.7, df_y, 9.5, 0.85, "#1e293b", "PDF/DOCX -> Text -> Clauses -> Vectors -> Qdrant")
sm_box(25.7, df_y - 1.0, 9.5, 0.85, "#1e293b", "Contract A + B -> Pair by type -> Cosine sim -> Risk scan")
sm_box(25.7, df_y - 2.0, 9.5, 0.85, "#1e293b", "Pairs + Precedent (RAG) -> LLM batch -> Redline JSON")
sm_box(25.7, df_y - 3.0, 9.5, 0.85, "#1e293b", "Redline JSON -> DOCX (track changes) / HTML / PDF")

# ═══════════════════════════════════════════════════════════════════════════
# KEY SPECS (top right)
# ═══════════════════════════════════════════════════════════════════════════
panel(25.3, 22.2, 10.3, 4.2, "KEY SPECS", P["amber"])

specs = [
    ("Embedding dim", "1024 (dense) + sparse TF"),
    ("Vector DB", "Qdrant / cosine distance"),
    ("LLM batch size", "3 clause pairs per call"),
    ("Clause types", "22 types / 600+ risk keywords"),
    ("Similarity guard", ">=95% text -> skip comparison"),
    ("Auth", "JWT HS256 / access + refresh tokens"),
    ("Precedent", "Top-2 RAG per clause pair"),
    ("Export formats", "DOCX / HTML / PDF / JSON"),
]
for i, (k, v) in enumerate(specs):
    sy = 25.8 - i * 0.42
    ax.text(25.7, sy, f"{k}:", fontsize=8, fontweight="bold", color="#f59e0b", zorder=5)
    ax.text(28.5, sy, v, fontsize=7.8, color="#e2e8f0", zorder=5)

# ═══════════════════════════════════════════════════════════════════════════
# LEGEND
# ═══════════════════════════════════════════════════════════════════════════
lx, ly = 32.8, 10.5
ax.text(lx, ly + 0.5, "LEGEND", fontsize=9, fontweight="bold", color="#94a3b8", zorder=6)
legend = [
    (P["blue"], "Upload / Store"),
    (P["violet"], "Extract / Segment"),
    (P["pink"], "Embed / Index"),
    (P["orange"], "Compare / Guard"),
    (P["amber"], "LLM Redline"),
    (P["emerald"], "Risk / Export"),
    (P["lime"], "CI/CD"),
    (P["slate"], "Infrastructure"),
]
for i, (c, l) in enumerate(legend):
    yy = ly - 0.42 * i
    b = FancyBboxPatch((lx, yy - 0.1), 0.3, 0.22, boxstyle="round,pad=0.03",
        facecolor=c, edgecolor="white", linewidth=0.7, alpha=0.9, zorder=5)
    ax.add_patch(b)
    ax.text(lx + 0.5, yy, l, fontsize=7.5, color="#cbd5e1", va="center", zorder=5)

# ═══════════════════════════════════════════════════════════════════════════
# VERSION STAMP
# ═══════════════════════════════════════════════════════════════════════════
ax.text(35.5, 0.3, "Legal RAG v1.0 \u00b7 Production Architecture \u00b7 Feb 2026",
        ha="right", fontsize=7, color="#475569", zorder=5)

# Save
out = "/Users/taranjotkaur/Downloads/legal_RAG/docs/legal_rag_pipeline.png"
fig.savefig(out, dpi=200, bbox_inches="tight", facecolor=fig.get_facecolor(), pad_inches=0.5)
plt.close()
print(f"Saved: {out}")
