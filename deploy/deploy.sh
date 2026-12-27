#!/usr/bin/env bash
# Pull the latest code and redeploy.
# Run manually on the server (`./deploy/deploy.sh`) or via GitHub Actions + AWS SSM.
set -euo pipefail

cd "$(dirname "$0")"

echo "==> Pulling latest main..."
git -C .. fetch origin main
git -C .. checkout main
git -C .. pull --ff-only origin main

echo "==> Building and restarting containers..."
docker compose up -d --build --remove-orphans
docker image prune -f >/dev/null

echo "==> Waiting for API container to become healthy..."
for i in $(seq 1 24); do
  if docker compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)" >/dev/null 2>&1; then
    echo "API is healthy."
    break
  fi
  if [[ "$i" -eq 24 ]]; then
    echo "API did not become healthy in time." >&2
    docker compose logs --tail=50 api migrate
    exit 1
  fi
  sleep 5
done

docker compose ps
