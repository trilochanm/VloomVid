#!/usr/bin/env bash
# Prune generated media files older than RETENTION_DAYS (default: 30) from the Docker media volume.
# Optional cron example (runs daily at 3:30 AM):
#   30 3 * * * /home/ubuntu/ai-video-generator/deploy/cleanup-media.sh >> /var/log/trelon-cleanup.log 2>&1
set -euo pipefail

cd "$(dirname "$0")"
RETENTION_DAYS="${RETENTION_DAYS:-30}"

echo "==> Pruning generated media older than ${RETENTION_DAYS} days..."
docker compose exec -T api sh -c "
  if [ -d /data/outputs ]; then
    find /data/outputs -type f -mtime +${RETENTION_DAYS} -print -delete
  fi
"
echo "==> Cleanup complete."
