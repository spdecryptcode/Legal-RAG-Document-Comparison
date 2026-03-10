#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════
# Legal RAG — Backup Script
# Backs up PostgreSQL, Qdrant snapshots, and MinIO data.
# ══════════════════════════════════════════════════════════════════
set -euo pipefail

# ── Configuration ────────────────────────────────────────────────
BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_NAME="legalrag_backup_${TIMESTAMP}"
BACKUP_PATH="${BACKUP_DIR}/${BACKUP_NAME}"

# Database
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-legal_rag}"
DB_USER="${DB_USER:-legalrag}"
PGPASSWORD="${PGPASSWORD:-devpassword}"
export PGPASSWORD

# MinIO
MINIO_ALIAS="${MINIO_ALIAS:-local}"
MINIO_ENDPOINT="${MINIO_ENDPOINT:-http://localhost:9000}"
MINIO_ACCESS_KEY="${MINIO_ACCESS_KEY:-minioadmin}"
MINIO_SECRET_KEY="${MINIO_SECRET_KEY:-minioadmin}"

# Qdrant
QDRANT_HOST="${QDRANT_HOST:-localhost}"
QDRANT_PORT="${QDRANT_PORT:-6333}"
QDRANT_COLLECTION="${QDRANT_COLLECTION:-legal_clauses}"

# Retention
RETENTION_DAYS="${RETENTION_DAYS:-30}"

# ── Functions ────────────────────────────────────────────────────
log() { echo "[$(date '+%H:%M:%S')] $*"; }
err() { echo "[$(date '+%H:%M:%S')] ERROR: $*" >&2; }

cleanup_old_backups() {
    log "Cleaning backups older than ${RETENTION_DAYS} days..."
    find "${BACKUP_DIR}" -maxdepth 1 -name "legalrag_backup_*" -mtime +"${RETENTION_DAYS}" -exec rm -rf {} + 2>/dev/null || true
}

backup_postgres() {
    log "Backing up PostgreSQL..."
    local dump_file="${BACKUP_PATH}/postgres_${DB_NAME}.sql.gz"
    pg_dump \
        -h "${DB_HOST}" \
        -p "${DB_PORT}" \
        -U "${DB_USER}" \
        -d "${DB_NAME}" \
        --no-owner \
        --no-privileges \
        --format=custom \
        | gzip > "${dump_file}"
    local size=$(du -sh "${dump_file}" | cut -f1)
    log "  PostgreSQL backup: ${size} → ${dump_file}"
}

backup_minio() {
    log "Backing up MinIO buckets..."

    # Configure mc alias if not exists
    if ! mc alias list "${MINIO_ALIAS}" &>/dev/null; then
        mc alias set "${MINIO_ALIAS}" "${MINIO_ENDPOINT}" "${MINIO_ACCESS_KEY}" "${MINIO_SECRET_KEY}" --api s3v4 2>/dev/null || true
    fi

    local minio_backup="${BACKUP_PATH}/minio"
    mkdir -p "${minio_backup}"

    for bucket in raw-uploads processed exports; do
        log "  Syncing bucket: ${bucket}..."
        mc mirror "${MINIO_ALIAS}/${bucket}" "${minio_backup}/${bucket}" --overwrite 2>/dev/null || {
            err "Failed to backup bucket '${bucket}' (may not exist)."
        }
    done

    local size=$(du -sh "${minio_backup}" 2>/dev/null | cut -f1)
    log "  MinIO backup: ${size}"
}

backup_qdrant() {
    log "Backing up Qdrant collection..."
    local snapshot_dir="${BACKUP_PATH}/qdrant"
    mkdir -p "${snapshot_dir}"

    # Create snapshot via REST API
    local response
    response=$(curl -sf -X POST \
        "http://${QDRANT_HOST}:${QDRANT_PORT}/collections/${QDRANT_COLLECTION}/snapshots" \
        -H "Content-Type: application/json" 2>/dev/null) || {
        err "Failed to create Qdrant snapshot. Is Qdrant running?"
        return 1
    }

    # Extract snapshot name
    local snapshot_name
    snapshot_name=$(echo "${response}" | python3 -c "import sys,json; print(json.load(sys.stdin)['result']['name'])" 2>/dev/null) || {
        err "Failed to parse Qdrant snapshot response."
        return 1
    }

    # Download snapshot
    curl -sf -o "${snapshot_dir}/${snapshot_name}" \
        "http://${QDRANT_HOST}:${QDRANT_PORT}/collections/${QDRANT_COLLECTION}/snapshots/${snapshot_name}" || {
        err "Failed to download Qdrant snapshot."
        return 1
    }

    local size=$(du -sh "${snapshot_dir}/${snapshot_name}" 2>/dev/null | cut -f1)
    log "  Qdrant snapshot: ${size} → ${snapshot_dir}/${snapshot_name}"
}

create_manifest() {
    cat > "${BACKUP_PATH}/manifest.json" <<EOF
{
    "backup_name": "${BACKUP_NAME}",
    "timestamp": "${TIMESTAMP}",
    "components": {
        "postgres": {"database": "${DB_NAME}"},
        "minio": {"buckets": ["raw-uploads", "processed", "exports"]},
        "qdrant": {"collection": "${QDRANT_COLLECTION}"}
    },
    "created_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF
    log "Manifest written to ${BACKUP_PATH}/manifest.json"
}

# ── Main ─────────────────────────────────────────────────────────
main() {
    log "═══════════════════════════════════════════════════════"
    log "Legal RAG Backup — ${BACKUP_NAME}"
    log "═══════════════════════════════════════════════════════"

    mkdir -p "${BACKUP_PATH}"

    local failures=0

    backup_postgres || ((failures++))
    backup_minio || ((failures++))
    backup_qdrant || ((failures++))
    create_manifest

    cleanup_old_backups

    # Create tarball
    log "Creating archive..."
    tar -czf "${BACKUP_DIR}/${BACKUP_NAME}.tar.gz" -C "${BACKUP_DIR}" "${BACKUP_NAME}"
    rm -rf "${BACKUP_PATH}"

    local total_size=$(du -sh "${BACKUP_DIR}/${BACKUP_NAME}.tar.gz" | cut -f1)

    log "═══════════════════════════════════════════════════════"
    if [[ ${failures} -gt 0 ]]; then
        err "Backup completed with ${failures} failure(s)."
        log "Archive: ${BACKUP_DIR}/${BACKUP_NAME}.tar.gz (${total_size})"
        exit 1
    else
        log "Backup completed successfully!"
        log "Archive: ${BACKUP_DIR}/${BACKUP_NAME}.tar.gz (${total_size})"
    fi
}

main "$@"
