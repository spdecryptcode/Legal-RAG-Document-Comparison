#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Legal RAG — EC2 User Data / Bootstrap Script
# Installs Docker, NVIDIA drivers, and starts the application.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail
exec > /var/log/user-data.log 2>&1

echo "=== Legal RAG Bootstrap — $(date) ==="

# ── System packages ──────────────────────────────────────────
dnf update -y
dnf install -y docker git make jq htop tmux

# ── Docker ───────────────────────────────────────────────────
systemctl enable docker
systemctl start docker
usermod -aG docker ec2-user

# Docker Compose plugin
DOCKER_COMPOSE_VERSION="v2.28.1"
mkdir -p /usr/local/lib/docker/cli-plugins
curl -SL "https://github.com/docker/compose/releases/download/$${DOCKER_COMPOSE_VERSION}/docker-compose-linux-x86_64" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose

# ── NVIDIA Container Toolkit ─────────────────────────────────
# Install NVIDIA drivers (if not in AMI)
if ! command -v nvidia-smi &>/dev/null; then
  dnf install -y kernel-devel kernel-headers
  dnf config-manager --add-repo \
    https://developer.download.nvidia.com/compute/cuda/repos/rhel9/x86_64/cuda-rhel9.repo
  dnf install -y cuda-drivers
fi

# NVIDIA Container Toolkit
distribution=$(. /etc/os-release; echo $ID$VERSION_ID)
curl -s -L https://nvidia.github.io/libnvidia-container/stable/rpm/nvidia-container-toolkit.repo \
  | tee /etc/yum.repos.d/nvidia-container-toolkit.repo
dnf install -y nvidia-container-toolkit
nvidia-ctk runtime configure --runtime=docker
systemctl restart docker

# ── Application ──────────────────────────────────────────────
APP_DIR="/opt/legal-rag"
mkdir -p $APP_DIR
cd $APP_DIR

# Clone repo (or copy from S3 in production)
# git clone <repo-url> .

# Create data directories
mkdir -p data/{postgres,redis,qdrant,minio,models,backups}

# Create .env from environment
cat > .env <<'ENVFILE'
ENV=${environment}
DATABASE_URL=postgresql+asyncpg://legalrag:$(openssl rand -base64 32 | tr -dc 'a-zA-Z0-9' | head -c 24)@postgres:5432/legal_rag
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1
QDRANT_HOST=qdrant
MINIO_ENDPOINT=http://minio:9000
SECRET_KEY=$(openssl rand -base64 48)
LLM_BASE_URL=http://vllm:8000/v1
LLM_MODEL=TheBloke/Llama-2-8B-Chat-AWQ
ENVFILE

echo "=== Bootstrap complete — $(date) ==="
echo "Run: cd $APP_DIR && docker compose -f docker-compose.yml up -d"
