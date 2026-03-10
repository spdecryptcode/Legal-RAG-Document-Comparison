# Legal RAG System

> Production-ready Retrieval-Augmented Generation system for legal contract review, clause comparison, risk detection, and AI-assisted redlining — with **zero data leaving your environment**.

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green?logo=fastapi)
![React](https://img.shields.io/badge/React-18-61dafb?logo=react&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ed?logo=docker&logoColor=white)

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Quick Start](#quick-start-local-development)
- [Project Structure](#project-structure)
- [API](#api)
- [Development](#development)
- [Testing](#testing)
- [Deployment](#deployment)
- [Documentation](#documentation)

---

## Overview

Legal RAG ingests legal contracts (PDF/DOCX), segments them into clauses, generates semantic embeddings, retrieves similar historical clauses, detects risks and deviations, and produces AI-grounded redline suggestions — all backed by a locally-hosted LLM (Llama 3 via Ollama for dev, vLLM for production).

Every LLM output is validated and traceable to its source clauses, providing a full audit trail suitable for production legal workflows.

---

## Features

| Feature | Details |
|---|---|
| **Multi-format ingestion** | PDF (including scanned/OCR via Tesseract), DOCX with metadata extraction |
| **Legal-aware chunking** | Rule-based clause segmentation preserving hierarchical structure |
| **Hybrid semantic search** | Dense (BGE-large-en-v1.5) + sparse retrieval, configurable weights |
| **Risk detection** | Per-clause-type thresholds, keyword flagging, novelty detection |
| **AI redlining** | LLM suggestions grounded in retrieved precedent with source citations |
| **Contract comparison** | Side-by-side clause diffing across document versions |
| **Full audit trail** | Every action logged, every AI output validated and traceable |
| **Air-gapped by design** | All inference runs locally — no data sent to external APIs |

---

## Architecture

```
Client Browser
      │
      ▼ (HTTPS)
┌──────────────────────────────────────────────────┐
│   Docker Compose (Single Server)                 │
│                                                  │
│   nginx (:443) ──► React SPA + API proxy         │
│   ├── api          FastAPI :8000                 │
│   ├── worker       Celery (async processing)     │
│   ├── llm          vLLM / Ollama :8001           │
│   ├── qdrant       Vector DB :6333               │
│   ├── postgres     PostgreSQL 16 :5432           │
│   ├── redis        Cache + Celery broker :6379   │
│   ├── minio        S3-compatible storage :9000   │
│   └── monitoring   Prometheus + Grafana :3000    │
└──────────────────────────────────────────────────┘
```

**Processing pipeline:**

```
Upload (PDF/DOCX)
  └─► Ingestion (text + metadata extraction)
        └─► Segmentation (clause-level chunking)
              └─► Embeddings (BGE-large-en-v1.5, ONNX)
                    └─► Qdrant (upsert vectors)
                          └─► Retrieval (hybrid dense+sparse, rerank)
                                └─► Comparison / Risk Detection
                                      └─► Redlining (LLM + citations)
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| **API** | FastAPI, Uvicorn, SlowAPI (rate limiting) |
| **Frontend** | React 18, TypeScript, Tailwind CSS, Vite, TanStack Query |
| **Async tasks** | Celery, Redis |
| **Database** | PostgreSQL 16, SQLAlchemy 2.0 (async), Alembic |
| **Vector DB** | Qdrant v1.12 |
| **Embeddings** | `BAAI/bge-large-en-v1.5` (ONNX, CPU, 1024-dim) |
| **LLM** | Llama 3.1-8B — Ollama (dev) / vLLM (prod) |
| **Document parsing** | pdfplumber, PyMuPDF, python-docx, Tesseract OCR |
| **NLP** | spaCy (`en_core_web_trf`) |
| **Object storage** | MinIO (S3-compatible) |
| **Auth** | JWT — HS256, 30-min access / 7-day refresh |
| **Monitoring** | Prometheus + Grafana |
| **Infrastructure** | Docker Compose (dev) / Terraform + AWS EC2 (prod) |

---

## Quick Start (Local Development)

### Prerequisites

- macOS (Apple Silicon recommended) or Linux
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) ≥ 4.x
- Python 3.12+
- Node.js 20+
- [Ollama](https://ollama.com)

### 1. Clone

```bash
git clone <repo-url> legal_RAG
cd legal_RAG
```

### 2. Start infrastructure services

```bash
make infra-up
```

Starts PostgreSQL, Redis, Qdrant, and MinIO in Docker. All data is persisted in `./data/`.

### 3. Set up the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m spacy download en_core_web_trf
cp ../.env.example .env      # review and adjust values as needed
alembic upgrade head          # run migrations
python ../scripts/create_admin.py
```

### 4. Pull and start the LLM

```bash
ollama pull llama3.1:8b
ollama serve                  # skip if Ollama is already running as a service
```

### 5. Start the backend

```bash
# Terminal 1 — API server
make dev-api

# Terminal 2 — Celery worker
make dev-worker
```

### 6. Start the frontend

```bash
cd frontend
npm install
npm run dev
```

### 7. Open the app

| Service | URL |
|---|---|
| **Frontend** | http://localhost:5173 |
| **API Docs (Swagger)** | http://localhost:8000/docs |
| **API Docs (ReDoc)** | http://localhost:8000/redoc |
| pgAdmin | http://localhost:5050 |
| MinIO Console | http://localhost:9001 |
| RedisInsight | http://localhost:5540 |
| Grafana | http://localhost:3000 |
| Qdrant Dashboard | http://localhost:6333/dashboard |

---

## Project Structure

```
legal_RAG/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # REST endpoints (auth, contracts, search,
│   │   │                    #   analysis, redline, export, jobs, health)
│   │   ├── clients/         # External service clients (Qdrant, MinIO, LLM)
│   │   ├── db/              # Async database session & repositories
│   │   ├── models/          # SQLAlchemy ORM (contract, clause, job, user, audit)
│   │   ├── schemas/         # Pydantic request/response models
│   │   ├── services/        # Business logic pipeline
│   │   │   ├── ingestion.py
│   │   │   ├── segmentation.py
│   │   │   ├── embeddings.py
│   │   │   ├── retrieval.py
│   │   │   ├── comparison.py
│   │   │   ├── redlining.py
│   │   │   └── pipeline.py
│   │   ├── utils/           # Shared utilities
│   │   └── workers/         # Celery task definitions
│   ├── tests/
│   │   ├── unit/            # 11 unit test modules
│   │   ├── integration/     # API integration tests
│   │   └── eval/            # Retrieval quality evaluation
│   └── alembic/             # Database migrations
├── frontend/
│   └── src/
│       ├── pages/           # Login, Dashboard, Contracts, Compare,
│       │                    #   Search, Redline pages
│       ├── components/      # Layout, FileUpload, UI primitives
│       ├── api/             # Axios API client layer
│       ├── hooks/           # Custom React hooks
│       └── types/           # TypeScript types
├── docker/                  # Dockerfiles, nginx config, monitoring
├── config/                  # risk_keywords.yaml, thresholds
├── scripts/                 # Admin, batch processing, backup scripts
├── infra/terraform/         # AWS EC2 production deployment
├── docs/                    # Full documentation (see below)
└── data/                    # Local dev data (gitignored)
```

---

## API

The API follows REST conventions and is versioned under `/api/v1/`. Interactive documentation is available at `http://localhost:8000/docs` when running locally.

**Key endpoint groups:**

| Group | Base path | Description |
|---|---|---|
| Auth | `/api/v1/auth` | Register, login, token refresh |
| Contracts | `/api/v1/contracts` | Upload, list, retrieve, delete contracts |
| Search | `/api/v1/search` | Hybrid semantic clause search |
| Analysis | `/api/v1/analysis` | Risk detection, clause analysis |
| Redline | `/api/v1/redline` | AI-generated redline suggestions |
| Export | `/api/v1/export` | Download results |
| Jobs | `/api/v1/jobs` | Background job status |
| Health | `/api/v1/health` | Liveness / readiness probes |

See [docs/api/API_REFERENCE.md](docs/api/API_REFERENCE.md) for full request/response examples.

---

## Development

```bash
# Infrastructure
make infra-up          # Start Docker services (postgres, redis, qdrant, minio)
make infra-down        # Stop services
make dev               # Start API + worker + UI concurrently

# Database
make migrate           # Apply pending Alembic migrations
make migrate-new       # Create a new migration
make db-reset          # Drop and recreate the database
make seed              # Load sample data

# Code quality
make lint              # ruff + mypy
make lint-fix          # auto-fix lint issues
make format            # black / ruff format
make typecheck         # mypy strict
make quality           # lint + typecheck + test
```

---

## Testing

```bash
make test              # All tests
make test-unit         # Unit tests only
make test-integration  # Integration tests (requires running services)
make test-cov          # Tests with coverage report
make test-eval         # Retrieval quality evaluation
```

Unit tests cover: auth, segmentation, comparison, redlining, schemas, models, hashing, config, and text utilities. Integration tests cover the full API surface.

---

## Deployment

**Docker Compose (single server — recommended for most deployments):**

```bash
make docker-build      # Build production images
make docker-up         # Start full stack
make logs-api          # Tail API logs
make logs-worker       # Tail worker logs
```

**AWS (Terraform):**

Infrastructure-as-code lives in `infra/terraform/`. See [docs/deployment/DEPLOYMENT.md](docs/deployment/DEPLOYMENT.md) for the full guide including SSL termination, environment variables, and monitoring setup.

---

## Documentation

| Document | Description |
|---|---|
| [Architecture](docs/architecture/ARCHITECTURE.md) | System design, data flow, ADRs |
| [API Reference](docs/api/API_REFERENCE.md) | All endpoints with request/response examples |
| [Deployment](docs/deployment/DEPLOYMENT.md) | Local dev, Docker Compose, AWS production |
| [Module 1 — Ingestion](docs/modules/MODULE_1_INGESTION.md) | PDF/DOCX parsing and OCR |
| [Module 2 — Segmentation](docs/modules/MODULE_2_SEGMENTATION.md) | Clause-level chunking |
| [Module 3 — Embeddings](docs/modules/MODULE_3_EMBEDDINGS.md) | ONNX embedding pipeline |
| [Module 4 — Retrieval](docs/modules/MODULE_4_RETRIEVAL.md) | Hybrid dense+sparse search |
| [Module 5 — Comparison](docs/modules/MODULE_5_COMPARISON.md) | Contract diff and scoring |
| [Module 6 — Redlining](docs/modules/MODULE_6_REDLINING.md) | LLM grounded suggestions |
| [Module 7 — API](docs/modules/MODULE_7_API.md) | FastAPI layer details |
| [Module 8 — Frontend](docs/modules/MODULE_8_FRONTEND.md) | React app guide |
| [Module 9 — Infrastructure](docs/modules/MODULE_9_INFRASTRUCTURE.md) | Docker, Terraform, monitoring |
| [Backup & Restore](docs/runbooks/BACKUP_RESTORE.md) | Operational runbook |
| [Monitoring](docs/runbooks/MONITORING.md) | Prometheus / Grafana guide |
| [Troubleshooting](docs/runbooks/TROUBLESHOOTING.md) | Common issues and fixes |

---