#!/usr/bin/env bash
# Rehearse `bench migrate` of an encrypted Home Office production backup on an
# isolated scratch stack running the upstream RC image. Never touches the VPS.
#
# Usage:
#   HO_IMAGE=<digest> bash scripts/ci/upstream_migration_rehearsal.sh <archive.age> <age-key>
#
# The archive is the age-encrypted tar produced by scripts/backup_stack.sh
# (database .sql.gz, public/private files tarballs, site_config.json).
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
COMPOSE="$ROOT/deploy/vps/docker-compose.yml"
ARCHIVE=${1:?usage: upstream_migration_rehearsal.sh <archive.age> <age-key>}
AGE_KEY=${2:?usage: upstream_migration_rehearsal.sh <archive.age> <age-key>}
IMAGE=${HO_IMAGE:?set HO_IMAGE to the digest-pinned upstream RC image}

command -v age >/dev/null || { echo "age is required" >&2; exit 1; }
[ -s "$ARCHIVE" ] && [ -s "$AGE_KEY" ] || { echo "missing archive or age key" >&2; exit 1; }

WORK=$(mktemp -d)
trap 'docker compose -f "$COMPOSE" down -v >/dev/null 2>&1 || true; rm -rf "$WORK" "$ROOT/deploy/vps/.env"' EXIT

python3 - "$WORK" "$ROOT" "$IMAGE" <<'PY'
import base64, json, os, shlex, sys
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
work, root, image = map(Path, sys.argv[1:])
k = Ed25519PrivateKey.generate()
priv = base64.urlsafe_b64encode(k.private_bytes(
    serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption())).rstrip(b"=").decode()
pub = base64.urlsafe_b64encode(k.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)).rstrip(b"=").decode()
keys = json.dumps({"k1": priv})
(root / "deploy" / "vps" / ".env").write_text("\n".join([
    f"HO_IMAGE={image}",
    "DB_ROOT_PASSWORD=t0-verify",
    "HO_ADMIN_PASSWORD=t0-verify-admin",
    "HO_SITE=office.internal",
    "HO_SITE_URL=http://127.0.0.1:8080",
    "HO_TENANT_ID=t_07aaaaaaaaaa",
    "HO_TENANT_DOMAINS=desk.hackabi.com",
    "HO_PRIMARY_DOMAIN=desk.hackabi.com",
    "HO_HTTP_PORT=18080",
    "OAUTH_STATE_SECRET=rehearsal-state-secret",
    "SUITE_WEBHOOK_SECRET=rehearsal-webhook-secret",
    "COLLAB_SIGNING_KID=k1",
    f"COLLAB_SIGNING_KEYS={keys}",
    f"GRANT_PUBLIC_KEY={pub}",
    "FLOW_SERVER_SECRET=rehearsal-flow-server-secret-0000000000000000000000000000",
    "HO_FLOW_ADAPTER_TOKEN=rehearsal-flow-adapter-token",
    "FLOW_MODEL_API_KEY=rehearsal-placeholder-key",
    "FLOW_MODEL_API_BASE=http://127.0.0.1:9/v1",
]) + "\n")
PY

echo "== decrypt production archive into scratch staging =="
age -d -i "$AGE_KEY" -o "$WORK/backup.tar" "$ARCHIVE"
mkdir -p "$WORK/restored"
tar xf "$WORK/backup.tar" -C "$WORK/restored"
rm -f "$WORK/backup.tar"
dbfile=$(find "$WORK/restored" -maxdepth 1 -name '*-database.sql.gz' | head -1)
[ -n "$dbfile" ] || { echo "no database dump in archive" >&2; exit 1; }
src_config="$WORK/restored/site_config.json"
[ -f "$src_config" ] || { echo "no site_config.json in archive" >&2; exit 1; }
encryption_key=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['encryption_key'])" "$src_config")
[ -n "$encryption_key" ] || { echo "no encryption_key in archive" >&2; exit 1; }

echo "== start scratch stack from upstream RC image =="
docker pull "$IMAGE"
cd "$ROOT/deploy/vps"
echo "== start infra only, then seed the fresh scratch site =="
docker compose -f "$COMPOSE" up -d db redis-cache redis-queue
docker compose -f "$COMPOSE" run --rm office-configurator
if ! docker compose -f "$COMPOSE" run --rm office-init; then
  echo "== office-init failed: last log lines =="
  docker compose -f "$COMPOSE" logs --tail 80 office-init || true
  exit 1
fi
echo "== start remaining scratch services =="
docker compose -f "$COMPOSE" up -d

echo "== restore encrypted backup data onto scratch DB (keeping scratch DB credentials) =="
backend=$(docker compose -f "$COMPOSE" ps -q office-backend)
scratch_config=$(mktemp)
docker cp "$backend:/home/frappe/frappe-bench/sites/office.internal/site_config.json" "$scratch_config"
python3 - "$scratch_config" "$encryption_key" <<'PY'
import json, sys
p = sys.argv[1]
conf = json.load(open(p))
conf["encryption_key"] = sys.argv[2]
json.dump(conf, open(p, "w"), indent=1)
PY
docker cp "$scratch_config" "$backend:/home/frappe/frappe-bench/sites/office.internal/site_config.json"
rm -f "$scratch_config"

docker cp "$dbfile" "$backend:/tmp/restore.sql.gz"
docker compose -f "$COMPOSE" exec -T office-backend bash -lc '
  set -e
  cd /home/frappe/frappe-bench/sites
  DB=$(/home/frappe/frappe-bench/env/bin/python -c "import json;print(json.load(open(\"office.internal/site_config.json\"))[\"db_name\"])")
  DBUSER=$(/home/frappe/frappe-bench/env/bin/python -c "import json;print(json.load(open(\"office.internal/site_config.json\"))[\"db_user\"])")
  DBPASS=$(/home/frappe/frappe-bench/env/bin/python -c "import json;print(json.load(open(\"office.internal/site_config.json\"))[\"db_password\"])")
  mariadb -h db -u root -p"$DB_ROOT_PASSWORD" -e "DROP DATABASE IF EXISTS \`$DB\`; CREATE DATABASE \`$DB\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON \`$DB\`.* TO \`$DBUSER\`@\"%\"; FLUSH PRIVILEGES;"
  zcat /tmp/restore.sql.gz | mariadb -h db -u "$DBUSER" -p"$DBPASS" "$DB"
  rm -f /tmp/restore.sql.gz
'

for tarball in "$WORK/restored"/*-files.tar "$WORK/restored"/*-private-files.tar; do
  [ -f "$tarball" ] || continue
  case "$tarball" in *-private-files.tar) dest="office.internal/private/files";; *) dest="office.internal/public/files";; esac
  docker cp "$tarball" "$backend:/tmp/restore-files.tar"
  docker compose -f "$COMPOSE" exec -T office-backend bash -lc "mkdir -p /home/frappe/frappe-bench/sites/$dest && tar xf /tmp/restore-files.tar -C /home/frappe/frappe-bench/sites/$dest && rm -f /tmp/restore-files.tar"
done

echo "== assert guarded patches.txt on RC image =="
docker compose -f "$COMPOSE" exec -T office-backend bash -lc '
  ! grep -Eq "^suite\.drive\.patches\.(build|adopt_drawings|cleanup)\s*$" \
    /home/frappe/frappe-bench/apps/suite/suite/patches.txt
'
echo "PASS\tdestructive Drive patches disabled"

echo "== bench migrate on restored production database =="
docker compose -f "$COMPOSE" exec -T office-backend bench --site office.internal migrate

echo "== smoke checks =="
for _ in $(seq 1 45); do
  code=$(curl -s -H 'Host: office.internal' -o /tmp/rehearsal-ping.json -w '%{http_code}' http://127.0.0.1:18080/api/method/ping || true)
  if [ "$code" = "200" ] && grep -q pong /tmp/rehearsal-ping.json; then break; fi
  sleep 2
done
[ "$code" = "200" ] || { echo "ping failed"; exit 1; }
HO_HOST_HEADER=office.internal bash "$ROOT/scripts/verify_assets.sh" http://127.0.0.1:18080
cfg=$(curl -s -H 'X-Frappe-Site-Name: office.internal' \
  http://127.0.0.1:18080/api/method/ho_tenant.api.public_config)
echo "$cfg" | grep -q '"drive"' || { echo "public_config missing drive: $cfg"; exit 1; }
flow=$(curl -s -H 'X-Frappe-Site-Name: office.internal' \
  http://127.0.0.1:18080/api/method/frappe.flow.api.api.is_enabled)
echo "$flow" | grep -q 'true' || { echo "Flow is_enabled did not return true: $flow"; exit 1; }
echo "PASS\tpublic_config and Flow availability GET"

docker compose -f "$COMPOSE" exec -T office-backend bash -lc '
  cd /home/frappe/frappe-bench/sites
  /home/frappe/frappe-bench/env/bin/python - <<PY
import frappe
frappe.init(site="office.internal", sites_path="."); frappe.connect()
frappe.set_user("Administrator")
print("installed apps:", frappe.get_installed_apps())
print("users:", frappe.db.count("User"))
print("files:", frappe.db.count("File"))
print("suite patches logged:", frappe.db.count("Patch Log", {"patch": ("like", "suite.%")}))
for dt in ("Drive Node", "Meet Room", "JMAP Account", "Suite Booking", "HO Tenant Settings", "Suite AI Settings"):
    print(dt, "exists:", bool(frappe.db.exists("DocType", dt)))
doc = frappe.get_doc("HO Tenant Settings")
assert doc.tenant_id, "HO Tenant Settings lost tenant_id during restore/migrate"
PY
'
echo "UPSTREAM MIGRATION REHEARSAL: PASS"
