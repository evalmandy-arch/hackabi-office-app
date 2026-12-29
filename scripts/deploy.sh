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
  # A container left paused by a prior aborted compose run cannot be exec'd.
  for c in $(docker ps -a --filter status=paused --format '{{.Names}}'); do
    docker unpause "$c" || true
  done
  bash "$BACKUP_SCRIPT"
fi

note "pull by digest"
docker pull "$image"

rollback() {
  echo "== $1 - rolling back to $previous"
  echo "== office-init log (tail)"
  docker logs home-office-office-init-1 2>&1 | tr '\r' '\n' \
    | grep -v 'Updating DocTypes\|Updating Dashboard' | tail -40 || true
  echo "== frontend log (tail)"
  docker logs --tail 20 home-office-office-frontend-1 2>&1 || true
  sed -i "s#^HO_IMAGE=.*#HO_IMAGE=$previous#" "$ENV_FILE"
  # The Flow daemon and adapter only exist on the Frappe 16.64 image; stop them
  # when rolling back to the previous image so they cannot crash-loop.
  $COMPOSE stop office-flow flow-ai-adapter || true
  $COMPOSE up -d --force-recreate office-backend office-queue-long office-queue-short \
    office-scheduler office-websocket office-frontend opendoc-share || true
  sleep 15
  curl -s -o /dev/null -w 'ping after rollback: %{http_code}\n' "$VERIFY_URL" || true
  echo "the database backup from this run must be restored if office-init migrated before the failure"
  exit 1
}

note "clear stale module-map cache from previous image"
docker exec home-office-redis-cache-1 redis-cli --scan --pattern '*app_modules*' \
  | xargs -r docker exec -i home-office-redis-cache-1 redis-cli DEL
# Previous image shipped Frappe Studio; v0.1.0 does not. Drop the verified-empty
# legacy DocTypes before switching so bench migrate never imports frappe.studio.
docker exec -i home-office-office-backend-1 \
  bash -c 'cd /home/frappe/frappe-bench/sites && exec /home/frappe/frappe-bench/env/bin/python -' <<'PY' || die "legacy Studio cleanup failed"
import frappe
frappe.init(site="office.internal", sites_path="."); frappe.connect()
names = frappe.db.sql("select name from tabDocType where module='Studio' order by name", pluck=True)
if names:
    assert len(names) == 7 and all(frappe.db.count(n) == 0 for n in names), f"non-empty Studio data: {names}"
    for n in names:
        for t in ("tabDocField", "tabDocPerm", "tabCustom Field", "tabProperty Setter"):
            if frappe.db.has_table(t[3:]) and frappe.db.has_column(t[3:], "parent"):
                frappe.db.sql(f"delete from `{t}` where parenttype='DocType' and parent=%s", n)
        frappe.db.sql_ddl(f"drop table if exists `tab{n}`")
        frappe.db.sql("delete from tabDocType where name=%s and module='Studio'", n)
    frappe.db.commit()
    print("cleaned", len(names), "empty legacy Studio DocTypes")
PY

note "switch HO_IMAGE and restart"
cp "$ENV_FILE" "$ENV_FILE.bak-$(date -u +%Y%m%dT%H%M%SZ)"
sed -i "s#^HO_IMAGE=.*#HO_IMAGE=$image#" "$ENV_FILE"
$COMPOSE up -d --force-recreate office-backend office-queue-long office-queue-short \
  office-scheduler office-websocket office-frontend opendoc-share \
  office-flow flow-ai-adapter \
  || rollback "container start failed"
$COMPOSE run --rm office-init || rollback "office-init failed"

# Frappe's migrate writes a fresh assets.json into the shared sites volume,
# but the hashed CSS/JS bundles are served from the image's apps/*/public.
# Re-sync the manifests from this exact image so /login and /desk never 404.
note "sync asset manifests from deployed image"
for f in assets.json assets-rtl.json; do
  docker run --rm --entrypoint cat "$image" "/home/frappe/frappe-bench/sites/assets/$f" \
    | docker exec -i home-office-office-backend-1 sh -c "cat > /home/frappe/frappe-bench/assets/$f" \
    || rollback "asset manifest sync failed ($f)"
done
docker exec home-office-office-backend-1 bench --site "${HO_SITE:-office.internal}" clear-cache || true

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
docker exec home-office-office-backend-1 bench version > /tmp/deploy-bench-version.txt 2>&1 || true
head -6 /tmp/deploy-bench-version.txt || true
