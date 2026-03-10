# Module 9: Docker & Infrastructure

## Purpose

Containerize all services for reproducible, portable deployment. Single Docker Compose for both dev and production.

## Docker Compose Files

| File | Purpose | Services |
|---|---|---|
| `docker-compose.dev.yml` | Local dev (infra + tools) | postgres, redis, qdrant, minio, pgadmin, redisinsight, prometheus, grafana |
| `docker-compose.yml` | Production (all services) | nginx, api, worker, llm, qdrant, postgres, redis, minio, monitoring |

## Docker Images

### `Dockerfile.api` (FastAPI + Celery)

Multi-stage build with dependency caching:

```dockerfile
# Stage 1: deps (cached unless pyproject.toml changes)
FROM python:3.12-slim AS deps
COPY pyproject.toml ./
RUN pip install --no-cache-dir .

# Stage 2: app (rebuilds only on source changes — ~15 sec)
FROM deps AS app
COPY app/ ./app/
```

Rebuild time: ~15 sec (source only) vs ~3 min (full reinstall).

### `Dockerfile.llm` (vLLM — Production Only)

Based on `vllm/vllm-openai:latest` with model weights mounted.

### `Dockerfile.ui` (React + Nginx — Production Only)

Multi-stage: `node:20-alpine` for build, `nginx:1.27-alpine` for serving.

## Health Check Dependencies

Services wait for dependencies to be healthy before starting:

```yaml
api:
  depends_on:
    postgres:
      condition: service_healthy
    redis:
      condition: service_healthy
    qdrant:
      condition: service_healthy
```

Prevents startup crashes when databases aren't ready.

## Resource Allocation (Production — g5.2xlarge)

| Service | CPU | RAM | GPU |
|---|---|---|---|
| vLLM | 2 | 10GB | Full A10G (24GB) |
| Qdrant | 2 | 8GB | — |
| PostgreSQL | 1 | 4GB | — |
| FastAPI | 2 | 4GB | — |
| Celery Worker | 2 | 4GB | — |
| Redis | 0.5 | 2GB | — |
| MinIO | 0.5 | 2GB | — |
| Nginx | 0.5 | 512MB | — |
| Monitoring | 0.5 | 1GB | — |
| **Total** | **~11** | **~35.5GB** | **24GB** |

Fits within g5.2xlarge (8 vCPU, 32 GB RAM) with some overcommit on CPU (acceptable for this workload pattern).

## Volumes (Production)

All data on `/data` EBS volume:

```
/data/
├── postgres/     # PostgreSQL data files
├── qdrant/       # Vector storage
├── redis/        # AOF persistence
├── minio/        # All uploaded files
└── models/       # LLM + embedding weights
```

## Security

- All ports bound to `127.0.0.1` except Nginx (80/443)
- Non-root users in all containers
- Read-only filesystems where possible
- No `--privileged` mode
- Restart policy: `unless-stopped`

## Terraform (AWS)

Minimal infrastructure:
- 1x EC2 g5.2xlarge
- 2x EBS (50GB root + 500GB data)
- 1x Elastic IP
- 1x Security Group (22, 80, 443)
- EBS snapshot lifecycle (daily, 30-day retention)

See `infra/` directory.
