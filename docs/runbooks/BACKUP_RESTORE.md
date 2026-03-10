# Runbook: Backup & Restore

## Automated Backup Schedule

| What | Method | Frequency | Retention | Location |
|---|---|---|---|---|
| All data | EBS snapshot | Daily | 30 days | AWS |
| PostgreSQL | `pg_dump` | Every 6 hours | 14 days | MinIO `backups` bucket |
| Qdrant | Snapshot API | Daily | 14 days | MinIO `backups` bucket |
| Cross-region | EBS snapshot copy | Weekly | 90 days | AWS secondary region |

## Manual Backup

### Full Backup

```bash
# On the EC2 instance
make backup
```

This runs:
1. `pg_dump` → MinIO
2. Qdrant snapshot → MinIO
3. Triggers EBS snapshot via AWS CLI

### PostgreSQL Only

```bash
docker compose exec postgres pg_dump -U legalrag legal_rag | gzip > backup_$(date +%Y%m%d_%H%M%S).sql.gz

# Upload to MinIO
aws --endpoint-url http://localhost:9000 s3 cp backup_*.sql.gz s3://backups/postgres/
```

### Qdrant Only

```bash
# Create snapshot
curl -X POST http://localhost:6333/collections/legal_clauses/snapshots

# List snapshots
curl http://localhost:6333/collections/legal_clauses/snapshots

# Download snapshot
curl http://localhost:6333/collections/legal_clauses/snapshots/<snapshot_name> -o qdrant_backup.snapshot
```

## Restore Procedures

### Full Instance Recovery

If the EC2 instance is lost:

1. Launch new g5.2xlarge from the same AMI
2. Create new EBS volume from latest snapshot
3. Attach to `/data`
4. Clone repo to `/opt/legal-rag`
5. Copy `.env` from SSM Parameter Store
6. `docker compose up -d`
7. Verify all services with `curl /api/v1/health`

### PostgreSQL Restore

```bash
# Stop the API and worker to prevent writes
docker compose stop api worker

# Find latest backup
aws --endpoint-url http://localhost:9000 s3 ls s3://backups/postgres/ --recursive | sort | tail -1

# Download
aws --endpoint-url http://localhost:9000 s3 cp s3://backups/postgres/backup_20260223.sql.gz .

# Restore
gunzip backup_20260223.sql.gz
docker compose exec -T postgres psql -U legalrag -d legal_rag < backup_20260223.sql

# Restart services
docker compose start api worker
```

### Qdrant Restore

```bash
# Stop services that write to Qdrant
docker compose stop api worker

# Upload snapshot to Qdrant
curl -X POST http://localhost:6333/collections/legal_clauses/snapshots/upload \
  -H "Content-Type: multipart/form-data" \
  -F "snapshot=@qdrant_backup.snapshot"

# Or recover from file path
curl -X PUT http://localhost:6333/collections/legal_clauses/snapshots/recover \
  -H "Content-Type: application/json" \
  -d '{"location": "file:///data/backups/qdrant/snapshot.tar"}'

# Restart services
docker compose start api worker
```

### Verify After Restore

```bash
# Check health
curl http://localhost:8000/api/v1/health

# Check contract count
docker compose exec postgres psql -U legalrag -d legal_rag -c "SELECT COUNT(*) FROM contracts;"

# Check Qdrant point count
curl http://localhost:6333/collections/legal_clauses | jq '.result.points_count'
```
