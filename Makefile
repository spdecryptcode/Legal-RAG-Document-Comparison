.PHONY: help setup dev down clean test lint format migrate seed docker-build docker-up docker-down logs

# Default target
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ──────────────────────────────────────────────────────────────────────────
# Setup
# ──────────────────────────────────────────────────────────────────────────

setup: ## Initial project setup (venv, deps, env file, data dirs)
	@echo "📦 Creating virtual environment..."
	cd backend && python3 -m venv .venv
	@echo "📥 Installing dependencies..."
	cd backend && .venv/bin/pip install -e ".[dev]"
	@echo "📄 Creating .env from example..."
	@test -f .env || cp .env.example .env
	@echo "📁 Creating data directories..."
	@mkdir -p data/{uploads,processed,exports,models,backups}
	@touch data/uploads/.gitkeep data/processed/.gitkeep data/exports/.gitkeep data/models/.gitkeep data/backups/.gitkeep
	@echo "✅ Setup complete. Edit .env with your settings."

install: ## Install backend dependencies
	cd backend && pip install -e ".[dev]"

# ──────────────────────────────────────────────────────────────────────────
# Development
# ──────────────────────────────────────────────────────────────────────────

infra-up: ## Start infrastructure services (Postgres, Redis, Qdrant, MinIO)
	docker compose -f docker-compose.dev.yml up -d postgres redis qdrant minio
	@echo "⏳ Waiting for services to be healthy..."
	@sleep 5
	@echo "✅ Infrastructure services running."

infra-down: ## Stop infrastructure services
	docker compose -f docker-compose.dev.yml down

dev-api: ## Run FastAPI dev server
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-worker: ## Run Celery worker
	cd backend && celery -A app.workers.celery_app worker --loglevel=info --concurrency=2

dev-ui: ## Run React dev server
	cd frontend && npm run dev

dev: ## Start full dev stack (infra + API + worker in background)
	@echo "🚀 Starting infrastructure..."
	$(MAKE) infra-up
	@echo "🚀 Starting API server..."
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
	@echo "🚀 Starting Celery worker..."
	cd backend && celery -A app.workers.celery_app worker --loglevel=info --concurrency=2 &
	@echo "✅ Dev stack running. API: http://localhost:8000"

ollama-pull: ## Pull the LLM model via Ollama
	ollama pull llama3.1:8b

# ──────────────────────────────────────────────────────────────────────────
# Database
# ──────────────────────────────────────────────────────────────────────────

migrate: ## Run Alembic migrations (upgrade to head)
	cd backend && alembic upgrade head

migrate-new: ## Create a new migration (usage: make migrate-new MSG="add users table")
	cd backend && alembic revision --autogenerate -m "$(MSG)"

migrate-down: ## Rollback last migration
	cd backend && alembic downgrade -1

db-reset: ## Reset database (drop all, re-migrate)
	cd backend && alembic downgrade base && alembic upgrade head

seed: ## Seed database with sample data
	cd backend && python scripts/seed_data.py

create-admin: ## Create admin user
	cd backend && python scripts/create_admin.py

# ──────────────────────────────────────────────────────────────────────────
# Testing
# ──────────────────────────────────────────────────────────────────────────

test: ## Run all tests
	cd backend && pytest -v

test-unit: ## Run unit tests only
	cd backend && pytest tests/unit -v

test-integration: ## Run integration tests only
	cd backend && pytest tests/integration -v --timeout=60

test-cov: ## Run tests with coverage report
	cd backend && pytest --cov=app --cov-report=term-missing --cov-report=html

test-eval: ## Run evaluation suite (retrieval quality, LLM quality)
	cd backend && pytest tests/eval -v --timeout=300

# ──────────────────────────────────────────────────────────────────────────
# Code Quality
# ──────────────────────────────────────────────────────────────────────────

lint: ## Run linter (ruff check)
	cd backend && ruff check .

lint-fix: ## Run linter with auto-fix
	cd backend && ruff check --fix .

format: ## Format code (ruff format)
	cd backend && ruff format .

typecheck: ## Run type checker (mypy)
	cd backend && mypy app/

quality: ## Run all quality checks (lint + typecheck + test)
	$(MAKE) lint
	$(MAKE) typecheck
	$(MAKE) test

# ──────────────────────────────────────────────────────────────────────────
# Docker (Production)
# ──────────────────────────────────────────────────────────────────────────

docker-build: ## Build all Docker images
	docker compose build

docker-up: ## Start all services in production mode
	docker compose up -d

docker-down: ## Stop all services
	docker compose down

docker-restart: ## Restart all services
	docker compose restart

logs: ## Tail all service logs
	docker compose logs -f --tail=100

logs-api: ## Tail API logs
	docker compose logs -f --tail=100 api

logs-worker: ## Tail worker logs
	docker compose logs -f --tail=100 worker

# ──────────────────────────────────────────────────────────────────────────
# Monitoring (Dev)
# ──────────────────────────────────────────────────────────────────────────

monitoring-up: ## Start monitoring stack (Prometheus, Grafana)
	docker compose -f docker-compose.dev.yml up -d prometheus grafana

monitoring-down: ## Stop monitoring stack
	docker compose -f docker-compose.dev.yml stop prometheus grafana

# ──────────────────────────────────────────────────────────────────────────
# Maintenance
# ──────────────────────────────────────────────────────────────────────────

backup: ## Create full backup (Postgres + Qdrant snapshots)
	./scripts/backup.sh

clean: ## Remove build artifacts and caches
	find backend -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find backend -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find backend -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find backend -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf backend/htmlcov backend/.coverage

clean-all: clean ## Remove everything including data volumes
	docker compose down -v
	rm -rf data/uploads/* data/processed/* data/exports/*
