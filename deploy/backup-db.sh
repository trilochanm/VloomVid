#!/usr/bin/env bash
# Nightly PostgreSQL backup to S3.
# Install on the server with:  crontab -e
#   30 2 * * * /home/ubuntu/trelon/deploy/backup-db.sh >> /home/ubuntu/trelon-backup.log 2>&1
# The EC2 instance role grants S3 access, so no AWS keys are stored here.
set -euo pipefail

cd "$(dirname "$0")"

BACKUP_BUCKET="$(grep -E '^BACKUP_BUCKET=' .env | cut -d= -f2- | tr -d '[:space:]')"
if [[ -z "${BACKUP_BUCKET}" ]]; then
  echo "BACKUP_BUCKET is not set in deploy/.env" >&2
  exit 1
fi

BACKUP_DIR="${HOME}/backups/trelon"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FILE="${BACKUP_DIR}/trelon-${STAMP}.sql.gz"

mkdir -p "${BACKUP_DIR}"
docker compose exec -T db pg_dump -U trelon -d trelon --no-owner | gzip > "${FILE}"
aws s3 cp "${FILE}" "s3://${BACKUP_BUCKET}/postgres/" --only-show-errors

# Keep one week of local copies; S3 lifecycle rules handle long-term retention.
find "${BACKUP_DIR}" -name 'trelon-*.sql.gz' -mtime +7 -delete

echo "$(date -u +%FT%TZ) backup uploaded: s3://${BACKUP_BUCKET}/postgres/$(basename "${FILE}")"
