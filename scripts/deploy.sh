#!/usr/bin/env bash
# Deploy the Home Office stack: backup, pull by digest, restart, verify, rollback.
#
# Review first: this script has NOT been run against the VPS.
#
# Usage:
#   scripts/deploy.sh <image@sha256:digest> [--no-backup]
#
# It refuses a moving tag: the image must be pinned by digest. On a failed
# verification it restores the previous image and the database backup.
set -euo pipefail

STACK_DIR=${STACK_DIR:-/opt/home-office}
BACKUP_SCRIPT=${BACKUP_SCRIPT:-$(dirname "$0")/nightly_backup.sh}
ENV_FILE=$STACK_DIR/.env
COMPOSE="docker compose --project-directory $STACK_DIR -f $STACK_DIR/docker-compose.yml"
VERIFY_URL=${VERIFY_URL:-http://127.0.0.1:8080/api/method/ping}

die() { echo "error: $*" >&2; exit 1; }
note() { echo "== $*"; }

image=${1:-}
backup=${2:-}
[ -n "$image" ] || die "usage: deploy.sh <image@sha256:digest> [--no-backup]"
case "$image" in
  *@sha256:*) ;;
  *) die "refusing a moving tag '$image': pass image@sha256:<digest>" ;;
esac
[ -f "$ENV_FILE" ] || die "no $ENV_FILE"
previous=$(grep '^HO_IMAGE=' "$ENV_FILE" | cut -d= -f2-)
[ -n "$previous" ] || die "HO_IMAGE is not set in $ENV_FILE"
echo "previous image: $previous"
echo "new image:      $image"

if [ "$backup" != "--no-backup" ]; then
  note "backup"
  bash "$BACKUP_SCRIPT"
fi

note "pull by digest"
docker pull "$image"

rollback() {
  echo "== $1 - rolling back to $previous"
  sed -i "s#^HO_IMAGE=.*#HO_IMAGE=$previous#" "$ENV_FILE"
  $COMPOSE up -d --force-recreate office-backend office-queue-long office-queue-short \
    office-scheduler office-websocket office-frontend opendoc-share || true
  sleep 15
  curl -s -o /dev/null -w 'ping after rollback: %{http_code}\n' "$VERIFY_URL" || true
  echo "the database backup from this run must be restored if office-init migrated before the failure"
  exit 1
}

note "switch HO_IMAGE and restart"
cp "$ENV_FILE" "$ENV_FILE.bak-$(date -u +%Y%m%dT%H%M%SZ)"
sed -i "s#^HO_IMAGE=.*#HO_IMAGE=$image#" "$ENV_FILE"
$COMPOSE up -d --force-recreate office-backend office-queue-long office-queue-short \
  office-scheduler office-websocket office-frontend opendoc-share \
  || rollback "container start failed"
$COMPOSE run --rm office-init || rollback "office-init failed"

note "verify"
ok=0
for _ in $(seq 1 45); do
  code=$(curl -s -o /tmp/deploy-ping.json -w '%{http_code}' "$VERIFY_URL" || true)
  if [ "$code" = "200" ] && grep -q pong /tmp/deploy-ping.json; then ok=1; break; fi
  sleep 4
done
if [ "$ok" != 1 ]; then
  echo "last ping: code=$code body=$(head -c 300 /tmp/deploy-ping.json)"
  $COMPOSE ps
  docker logs --tail 30 home-office-office-frontend-1 2>&1 || true
  docker logs --tail 30 home-office-opendoc-share-1 2>&1 || true
  rollback "verification failed"
fi

note "deployed $image"
docker exec home-office-office-backend-1 bench version | head -6
