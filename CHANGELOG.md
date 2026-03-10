# Changelog

All notable changes to the Legal RAG system will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Project scaffolding and directory structure
- FastAPI backend with async SQLAlchemy, Celery, JWT auth
- Docker Compose for local development (8 services)
- Module 1: Data Ingestion & Normalization (PDF, DOCX, OCR)
- Module 2: Clause Segmentation & Legal-Aware Chunking
- Module 3: Clause-Level Embeddings (BGE-large, ONNX CPU)
- Module 4: Vector Database & Retrieval (Qdrant, hybrid search, MMR)
- Module 5: Comparison & Risk Detection
- Module 6: LLM Redlining & Reasoning (Ollama/vLLM)
- React + Tailwind frontend with virtual scrolling, SSE streaming, WebSocket
- Prometheus + Grafana monitoring
- Configurable risk keywords (YAML)
- Full API with idempotency, GZip, rate limiting
- Terraform for AWS production deployment
- Comprehensive documentation
