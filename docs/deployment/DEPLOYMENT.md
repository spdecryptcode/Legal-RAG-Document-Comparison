# Deployment Guide

## Environments

| Environment | Infrastructure | LLM | Purpose |
|---|---|---|---|
| **Local Dev** | Docker Desktop (Mac) | Ollama (Metal GPU) | Development & testing |
| **Production** | AWS EC2 g5.2xlarge | vLLM (A10G GPU) | Live system |

---

## Local Development Setup

### Prerequisites

| Tool | Version | Install |
|---|---|---|
| macOS | Apple Silicon (M1+) | — |
| Docker Desktop | Latest | [docker.com](https://docker.com) |
| Python | 3.12+ | `brew install python@3.12` |
| Node.js | 20+ | `brew install node@20` |
| Ollama | Latest | `brew install ollama` |

### Step 1: Infrastructure Services

```bash
# Start all Docker services
make services-up

# Verify all healthy
docker compose -f docker-compose.dev.yml ps
```

**Services started:**

| Service | Port | UI |
|---|---|---|
| PostgreSQL | 5432 | — |
| Redis | 6379 | — |
| Qdrant | 6333 | http://localhost:6333/dashboard |
| MinIO | 9000, 9001 | http://localhost:9001 |
| pgAdmin | 5050 | http://localhost:5050 |
| RedisInsight | 5540 | http://localhost:5540 |
| Prometheus | 9090 | http://localhost:9090 |
| Grafana | 3000 | http://localhost:3000 |

### Step 2: LLM (Ollama)

```bash
# Pull model (one-time)
ollama pull llama3.3

# Start server (if not running as service)
ollama serve
```

Ollama runs natively on Apple Silicon using Metal GPU acceleration. The model loads into ~5GB of unified memory.

### Step 3: Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m spacy download en_core_web_trf

# Configure
cp ../.env.example .env

# Database setup
alembic upgrade head
python ../scripts/create_admin.py

# Start API (Terminal 1)
uvicorn app.main:app --reload --port 8000

# Start Celery worker (Terminal 2)
celery -A app.workers.celery_app worker --loglevel=info
```

### Step 4: Frontend

```bash
cd frontend
npm install
npm run dev
```

Access at http://localhost:5173

### Resetting Development Data

```bash
# Wipe all data and restart
make services-reset

# Re-run migrations
cd backend && alembic upgrade head
```

---

## AWS Production Deployment

### Infrastructure

**Single EC2 instance running Docker Compose with all services.**

| Resource | Specification |
|---|---|
| Instance | g5.2xlarge |
| vCPU | 8 |
| RAM | 32 GB |
| GPU | 1x NVIDIA A10G (24GB VRAM) |
| Root EBS | 50 GB gp3 |
| Data EBS | 500 GB gp3 (mounted at `/data`) |
| Elastic IP | Yes |
| OS | Ubuntu 22.04 (Deep Learning AMI) |

### Step 1: Provision with Terraform

```bash
cd infra

# Configure
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your values

# Deploy
terraform init
terraform plan
terraform apply
```

This creates:
- EC2 g5.2xlarge in a VPC
- 500GB EBS data volume
- Security group (22, 80, 443)
- Elastic IP
- EBS snapshot lifecycle (daily, 30-day retention)

### Step 2: Initial Server Setup

The Terraform `user_data.sh` script automatically:
1. Installs Docker + Docker Compose + NVIDIA Container Toolkit
2. Formats and mounts the `/data` EBS volume
3. Creates directory structure under `/data`
4. Copies `.env` from SSM Parameter Store
5. Pulls Docker images
6. Downloads model weights to `/data/models/`

### Step 3: Deploy Application

```bash
# SSH into instance
ssh -i ~/.ssh/legal-rag.pem ubuntu@<ELASTIC_IP>

# Clone repo
git clone <repo-url> /opt/legal-rag
cd /opt/legal-rag

# Configure production environment
cp .env.prod .env

# Start all services
docker compose up -d

# Run migrations
docker compose exec api alembic upgrade head

# Create admin user
docker compose exec api python /app/scripts/create_admin.py

# Setup HTTPS (requires domain pointed to Elastic IP)
docker compose exec nginx certbot --nginx -d legal-rag.yourdomain.com
```

### Step 4: Verify

```bash
# Check all services
docker compose ps

# Check health endpoint
curl https://legal-rag.yourdomain.com/api/v1/health

# Check logs
docker compose logs -f api
docker compose logs -f llm
```

### HTTPS Configuration

1. Point your domain's A record to the Elastic IP
2. Run certbot inside the nginx container
3. Certs auto-renew via cron (certbot renew)

### Updating the Application

```bash
cd /opt/legal-rag
git pull origin main

# Rebuild and restart
docker compose build api worker
docker compose up -d api worker

# Run new migrations (if any)
docker compose exec api alembic upgrade head
```

Zero-downtime: nginx continues serving while api containers restart.

---

## Backup & Restore

### Automated Backups

| What | How | Frequency | Retention |
|---|---|---|---|
| All data | EBS snapshot | Daily (AWS DLP) | 30 days |
| PostgreSQL | pg_dump → MinIO | Every 6 hours (cron) | 14 days |
| Qdrant | Snapshot API → MinIO | Daily (cron) | 14 days |
| Cross-region | EBS snapshot copy | Weekly | 90 days |

### Manual Backup

```bash
make backup
```

### Restore Procedures

#### Full Instance Recovery

1. Launch new EC2 from latest EBS snapshot
2. Attach as `/data` volume
3. Start Docker Compose
4. Verify services

#### Database Only

```bash
# List available backups in MinIO
aws --endpoint-url http://localhost:9000 s3 ls s3://backups/postgres/

# Restore latest
docker compose exec -T postgres psql -U legalrag legal_rag < backup.sql
```

#### Qdrant Only

```bash
# Restore from snapshot
curl -X POST http://localhost:6333/collections/legal_clauses/snapshots/recover \
  -H "Content-Type: application/json" \
  -d '{"location": "file:///data/backups/qdrant/snapshot.tar"}'
```

---

## Monitoring

### Grafana Dashboards

Access at `http://localhost:3000` (dev) or `https://yourdomain.com:3000` (prod, via SSH tunnel)

Pre-loaded dashboards:
- **System Overview**: CPU, RAM, disk, network across all containers
- **API Performance**: Request rate, latency percentiles, error rate
- **LLM Performance**: Inference time, tokens/sec, batch utilization
- **Retrieval Quality**: Search latency, cache hit rate, result counts
- **Celery Workers**: Queue depth, task duration, failure rate

### Alerts

| Condition | Severity | Action |
|---|---|---|
| LLM error rate > 5% (5min) | Critical | Check vLLM logs, GPU health |
| Retrieval p99 > 2s | Warning | Check Qdrant resources, index health |
| Celery queue > 50 tasks | Warning | Scale workers or investigate bottleneck |
| Disk usage > 80% | Warning | Expand EBS or clean exports |
| Any health check fails | Critical | Check service logs, restart if needed |

---

## Cost Estimate (AWS Production)

| Item | Monthly Cost |
|---|---|
| EC2 g5.2xlarge (1yr Reserved) | ~$555 |
| EBS 500GB gp3 (data) | ~$40 |
| EBS 50GB gp3 (root) | ~$4 |
| EBS Snapshots | ~$25 |
| Elastic IP | ~$4 |
| **Total** | **~$628/month** |

### Cost Optimization

- **Reserved Instance**: 37% savings vs on-demand
- **Spot Instance**: Up to 70% savings for non-production/testing
- **Right-sizing**: Monitor GPU utilization — if consistently low, consider g5.xlarge (16GB RAM, ~$365/mo reserved)
