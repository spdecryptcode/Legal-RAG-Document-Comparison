# Runbook: Monitoring & Alerting

## Monitoring Stack

| Component   | Tool           | Port  | Purpose                  |
|-------------|----------------|-------|--------------------------|
| Metrics     | Prometheus     | 9090  | Time-series metrics      |
| Dashboards  | Grafana        | 3000  | Visualization            |
| App Metrics | FastAPI `/metrics` | 8000 | Application metrics   |
| Vector DB   | Qdrant `/metrics`  | 6333 | Qdrant metrics        |
| LLM         | vLLM `/metrics`    | 8001 | LLM inference metrics |

## Key Metrics to Monitor

### Application Health

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| `http_request_duration_seconds{p99}` | > 2s | > 5s | Profile slow endpoints |
| `http_requests_total{status=~"5.."}` | > 1% | > 5% | Check logs |
| `celery_tasks_failed_total` | > 5/hour | > 20/hour | Check worker logs |
| `celery_queue_length` | > 50 | > 200 | Scale workers |
| `active_db_connections` | > 80% pool | > 95% pool | Increase pool / check leaks |

### LLM Performance

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| `llm_request_duration_seconds{p95}` | > 10s | > 30s | Check GPU, reduce batch |
| `llm_tokens_per_second` | < 20 | < 10 | Check GPU usage |
| `llm_error_rate` | > 1% | > 5% | Check LLM logs |
| `gpu_memory_utilization` | > 85% | > 95% | Reduce context length |
| `gpu_temperature_celsius` | > 80°C | > 90°C | Check cooling |

### Embeddings

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| `embedding_generation_seconds{p95}` | > 1s | > 3s | Check CPU / batch size |
| `embedding_cache_hit_ratio` | < 70% | < 50% | Check cache config |
| `embedding_queue_backlog` | > 100 | > 500 | Scale threads |

### Retrieval

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| `qdrant_search_duration_seconds{p95}` | > 200ms | > 1s | Check HNSW config |
| `qdrant_points_count` | N/A | 0 | Check embeddings pipeline |
| `retrieval_avg_relevance_score` | < 0.6 | < 0.4 | Check embedding quality |
| `redis_cache_hit_ratio` | < 60% | < 40% | Check TTL, warm cache |

### Infrastructure

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| `node_filesystem_avail_bytes` (EBS) | < 20% | < 10% | Expand volume |
| `node_memory_MemAvailable_bytes` | < 4GB | < 2GB | Kill processes / upgrade |
| `container_memory_usage_bytes` | > 80% limit | > 95% limit | Increase limit |
| `node_cpu_seconds_total` (avg) | > 70% | > 90% | Scale / optimize |

## Prometheus Configuration

```yaml
# prometheus.yml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'fastapi'
    metrics_path: /api/v1/metrics
    static_configs:
      - targets: ['api:8000']

  - job_name: 'qdrant'
    metrics_path: /metrics
    static_configs:
      - targets: ['qdrant:6333']

  - job_name: 'redis'
    static_configs:
      - targets: ['redis-exporter:9121']

  - job_name: 'postgres'
    static_configs:
      - targets: ['postgres-exporter:9187']

  - job_name: 'node'
    static_configs:
      - targets: ['node-exporter:9100']
```

## Grafana Dashboards

### Dashboard 1: System Overview
- Panels: CPU, Memory, Disk I/O, Network, Container status
- Refresh: 10s
- Data source: Prometheus

### Dashboard 2: API Performance
- Panels: Request rate, Latency P50/P95/P99, Error rate, Active connections
- Refresh: 10s
- Filters: endpoint, method, status_code

### Dashboard 3: Pipeline Performance
- Panels: Ingestion rate, Segmentation duration, Embedding throughput, LLM latency
- Panels: Queue depth, Active tasks, Failed tasks, Task duration
- Refresh: 30s

### Dashboard 4: LLM & Search
- Panels: Tokens/s, GPU utilization, GPU memory, Search latency, Cache hit ratio
- Refresh: 10s

## Health Check Endpoints

### API Health
```bash
# Quick health
curl http://localhost:8000/api/v1/health

# Detailed health (checks all dependencies)
curl http://localhost:8000/api/v1/health/detailed
```

Expected response:
```json
{
  "status": "healthy",
  "version": "0.1.0",
  "dependencies": {
    "postgres": { "status": "up", "latency_ms": 2 },
    "redis": { "status": "up", "latency_ms": 1 },
    "qdrant": { "status": "up", "latency_ms": 3 },
    "minio": { "status": "up", "latency_ms": 5 },
    "llm": { "status": "up", "model": "llama3.3", "latency_ms": 50 }
  }
}
```

### Dependency-Specific Health
```bash
# Qdrant
curl http://localhost:6333/healthz

# MinIO
curl http://localhost:9000/minio/health/live

# Redis
docker compose exec redis redis-cli ping

# Postgres
docker compose exec postgres pg_isready
```

## Log Analysis

### Structured Log Queries

```bash
# All errors in last hour
docker compose logs api --since 1h | jq 'select(.level == "error")'

# Slow requests (> 2s)
docker compose logs api --since 1h | jq 'select(.duration > 2.0)'

# LLM failures
docker compose logs api --since 1h | jq 'select(.event == "llm_request_failed")'

# Failed tasks
docker compose logs worker --since 1h | jq 'select(.level == "error")'
```

### Log Patterns to Watch

| Pattern | Meaning | Action |
|---------|---------|--------|
| `connection refused` | Service not reachable | Check target service |
| `out of memory` | OOM kill | Increase memory limit |
| `CUDA out of memory` | GPU OOM | Reduce batch size |
| `timeout` | Service slow | Profile, increase timeout |
| `duplicate key` | Race condition | Check idempotency |
| `hallucination_detected` | LLM unreliable output | Review prompt, check extractiveness |
