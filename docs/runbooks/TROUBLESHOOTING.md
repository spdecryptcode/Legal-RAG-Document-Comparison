# Runbook: Troubleshooting

## Common Issues

### 1. Service Won't Start

**Symptom**: `docker compose up` and a service exits immediately.

**Diagnosis**:
```bash
# Check logs
docker compose logs <service_name>

# Check if port is in use
lsof -i :<port_number>

# Check if volume has correct permissions
ls -la /data/<service>/
```

**Common causes**:
- Port already in use → stop conflicting process
- Volume permissions → `chown` to correct user
- Postgres: data directory not empty from a different version → `docker compose down -v` to reset
- Qdrant: corrupted storage → restore from snapshot

### 2. LLM Not Responding

**Symptom**: Redline generation hangs or returns timeout errors.

**Diagnosis**:
```bash
# Check LLM health (vLLM)
curl http://localhost:8001/health

# Check GPU utilization
nvidia-smi  # production
# or
ollama ps   # dev

# Check LLM container logs
docker compose logs llm --tail=50
```

**Common causes**:
- Model not downloaded → check `/data/models/` or run `ollama pull llama3.3`
- GPU out of memory → reduce `--gpu-memory-utilization` or restart container
- vLLM process crashed → check for CUDA errors in logs, restart container
- Ollama not running → `ollama serve`

**Fix**:
```bash
# Restart LLM container (production)
docker compose restart llm

# Or restart Ollama (dev)
pkill ollama && ollama serve
```

### 3. Qdrant Search Returns Empty Results

**Symptom**: Retrieval returns no results even though contracts are ingested.

**Diagnosis**:
```bash
# Check collection exists
curl http://localhost:6333/collections/legal_clauses | jq

# Check point count
curl http://localhost:6333/collections/legal_clauses | jq '.result.points_count'

# Check if embeddings were generated
docker compose exec postgres psql -U legalrag -d legal_rag \
  -c "SELECT status, COUNT(*) FROM contracts GROUP BY status;"
```

**Common causes**:
- Embeddings not generated yet → check contract status (should be `embedded` or `complete`)
- Collection not created → restart API (auto-creates on startup)
- Filter too restrictive → try search without filters
- Wrong embedding model version → rebuild embeddings

### 4. Database Connection Errors

**Symptom**: API returns 500 errors with database connection messages.

**Diagnosis**:
```bash
# Check Postgres is running
docker compose exec postgres pg_isready -U legalrag

# Check connections
docker compose exec postgres psql -U legalrag -d legal_rag \
  -c "SELECT count(*) FROM pg_stat_activity;"

# Check connection pool
docker compose logs api --tail=50 | grep -i "connection"
```

**Common causes**:
- Postgres not ready yet → wait for health check or restart
- Too many connections → increase `DB_POOL_SIZE` or check for connection leaks
- Postgres OOM → increase container memory limit

### 5. File Upload Fails

**Symptom**: 400 or 500 error when uploading contracts.

**Diagnosis**:
```bash
# Check MinIO is accessible
aws --endpoint-url http://localhost:9000 s3 ls

# Check bucket exists
aws --endpoint-url http://localhost:9000 s3 ls s3://raw-uploads/

# Check file size
ls -la <file>

# Check API logs
docker compose logs api --tail=50 | grep -i "upload\|error"
```

**Common causes**:
- File too large → increase `MAX_UPLOAD_SIZE_MB`
- Wrong file type → only `.pdf` and `.docx` accepted
- MinIO not running → restart MinIO container
- Bucket not created → buckets auto-create on API startup, restart API

### 6. Celery Tasks Stuck

**Symptom**: Jobs stay in "pending" state, no progress.

**Diagnosis**:
```bash
# Check worker is running
docker compose logs worker --tail=50

# Check Redis broker
docker compose exec redis redis-cli LLEN celery

# Check active tasks
docker compose exec worker celery -A app.workers.celery_app inspect active

# Check reserved tasks
docker compose exec worker celery -A app.workers.celery_app inspect reserved
```

**Common causes**:
- Worker crashed → check logs, restart worker
- Redis broker full → check memory, increase `maxmemory`
- Task failed silently → check Celery result backend in Redis
- Worker can't connect to a dependency → check network, service health

### 7. High Memory Usage

**Symptom**: Server running slow, OOM kills.

**Diagnosis**:
```bash
# Check per-container memory
docker stats --no-stream

# Check system memory
free -h  # Linux
vm_stat  # macOS
```

**Common causes**:
- Qdrant loading too many vectors into RAM → enable on-disk payload storage
- LLM model too large → check quantization, reduce context length
- PostgreSQL shared_buffers too high → reduce in postgresql.conf
- Memory leak in API → check with `tracemalloc`, restart container

### 8. Slow Retrieval

**Symptom**: Search takes > 1 second.

**Diagnosis**:
```bash
# Check Qdrant metrics
curl http://localhost:6333/metrics | grep "search"

# Check collection config
curl http://localhost:6333/collections/legal_clauses | jq '.result.config'

# Check if payload indexes exist
curl http://localhost:6333/collections/legal_clauses | jq '.result.payload_schema'
```

**Common causes**:
- Missing payload indexes → recreate collection with indexes
- HNSW not optimized → increase `ef` search parameter
- Too many vectors without sharding → consider collection sharding
- Redis cache not working → check Redis connectivity

## Emergency Procedures

### Complete System Restart

```bash
docker compose down
docker compose up -d
# Wait for health checks
sleep 30
curl http://localhost:8000/api/v1/health
```

### Rolling Restart (Zero Downtime)

```bash
# Restart one service at a time
docker compose restart api
sleep 10
docker compose restart worker
sleep 10
docker compose restart llm
```

### Nuclear Option (Full Reset)

**WARNING: Destroys all data.**

```bash
docker compose down -v
# Re-setup
docker compose up -d
docker compose exec api alembic upgrade head
docker compose exec api python scripts/create_admin.py
```
