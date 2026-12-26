#!/usr/bin/env bash
# Upgrade rehearsal: restore the real encrypted archive onto a PC scratch bench,
# overlay the release commit's app code, run bench migrate and post-deploy
# checks, then delete the scratch site. Never touches the live VPS.
set -uo pipefail
ARCHIVE=${1:?usage: upgrade_rehearsal.sh <archive.age> <age-key> <repo>}
AGE_KEY=${2:?usage: upgrade_rehearsal.sh <archive.age> <age-key> <repo>}
REPO=${3:?usage: upgrade_rehearsal.sh <archive.age> <age-key> <repo>}
BENCH=${SCRATCH_BENCH:-$HOME/.cache/ho-verify/frappe-bench}
MARIADB_SOCKET=${MARIADB_SOCKET:-$HOME/.cache/ho-verify/mariadb.sock}
DB_ROOT_PASSWORD=${DB_ROOT_PASSWORD:-t0-verify}
SITE=upgrade.internal
BENCH_BIN=${BENCH_BIN:-$BENCH/env/bin/bench}
[ -x "$BENCH_BIN" ] || BENCH_BIN="$HOME/.cache/ho-verify/venv/bin/bench"
SRC=$(mktemp -d)
trap 'rm -rf "$SRC"' EXIT

if ! mariadb --socket="$MARIADB_SOCKET" -uroot -p"$DB_ROOT_PASSWORD" -e 'SELECT 1' >/dev/null 2>&1; then
  rm -f "$MARIADB_SOCKET" "$HOME/.cache/ho-verify/mariadb.pid"
  nohup mariadbd --datadir="$HOME/.cache/ho-verify/mariadb" --socket="$MARIADB_SOCKET" \
    --pid-file="$HOME/.cache/ho-verify/mariadb.pid" --port=13306 --bind-address=127.0.0.1 \
    > "$HOME/.cache/ho-verify/mariadb.log" 2>&1 &
  for _ in $(seq 1 30); do
    mariadb --socket="$MARIADB_SOCKET" -uroot -p"$DB_ROOT_PASSWORD" -e 'SELECT 1' >/dev/null 2>&1 && break
    sleep 1
  done
fi
age -d -i "$AGE_KEY" -o - "$ARCHIVE" | tar xf - -C "$SRC" || exit 1
cd "$BENCH" || exit 1
if [ ! -d "sites/$SITE" ]; then
  "$BENCH_BIN" new-site "$SITE" --db-root-username root --db-root-password "$DB_ROOT_PASSWORD" \
    --admin-password upgrade-verify --no-mariadb-socket || exit 1
fi
dbname=$(env/bin/python -c "import json;print(json.load(open('sites/$SITE/site_config.json'))['db_name'])")
dbuser=$(env/bin/python -c "import json;print(json.load(open('sites/$SITE/site_config.json'))['db_user'])")
dbpass=$(env/bin/python -c "import json;print(json.load(open('sites/$SITE/site_config.json'))['db_password'])")
mariadb --socket="$MARIADB_SOCKET" -uroot -p"$DB_ROOT_PASSWORD" -e \
  "DROP USER IF EXISTS \`$dbuser\`@'%'; DROP USER IF EXISTS \`$dbuser\`@'localhost'; CREATE USER \`$dbuser\`@'%' IDENTIFIED BY '$dbpass'; CREATE USER \`$dbuser\`@'localhost' IDENTIFIED BY '$dbpass'; DROP DATABASE IF EXISTS \`$dbname\`; CREATE DATABASE \`$dbname\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON \`$dbname\`.* TO \`$dbuser\`@'%'; GRANT ALL PRIVILEGES ON \`$dbname\`.* TO \`$dbuser\`@'localhost'; FLUSH PRIVILEGES;" || exit 1
zcat "$SRC"/*database.sql.gz | mariadb --socket="$MARIADB_SOCKET" -uroot -p"$DB_ROOT_PASSWORD" "$dbname" || exit 1
mkdir -p "sites/$SITE/public/files" "sites/$SITE/private/files"
tar xf "$SRC"/*-files.tar -C "sites/$SITE/public/files" 2>/dev/null || true
tar xf "$SRC"/*-private-files.tar -C "sites/$SITE/private/files" 2>/dev/null || true
cp "$SRC/site_config.json" "sites/$SITE/site_config.json"
cp "$SRC/site_config.json" "$SRC/site_config.json.orig"
# The private base image's `suite` app is not present in the PC scratch bench.
env/bin/python - "$SITE" "sites/$SITE/site_config.json" <<'PY'
import json, sys, frappe
site, p = sys.argv[1], sys.argv[2]
cfg = json.load(open(p))
import os
available = set(os.listdir("apps")) | {"frappe"}
cfg["installed_apps"] = [a for a in cfg.get("installed_apps", []) if a in available] or ["frappe", "ho_tenant"]
json.dump(cfg, open(p, "w"), indent=1)
frappe.init(site=site, sites_path="sites")
frappe.connect()
apps = json.loads(frappe.db.get_global("installed_apps") or "[]")
frappe.db.set_global("installed_apps", json.dumps([a for a in apps if a in available]))
frappe.db.commit()
PY

echo "== overlay release commit app code"
rm -rf apps/ho_tenant
cp -r "$REPO/server/ho_tenant" apps/ho_tenant
grep -qx ho_tenant sites/apps.txt || printf '\nho_tenant\n' >> sites/apps.txt
sp=$(env/bin/python -c 'import site; print(site.getsitepackages()[0])')
echo "$PWD/apps/ho_tenant" > "$sp/ho_tenant.pth"
if [ -d apps/suite/suite_core/ai ]; then
  cp "$REPO/server/suite/suite_core/ai/gateway.py" apps/suite/suite_core/ai/gateway.py
fi

echo "== bench migrate (suite app lives in the private base image, not the PC bench)"
cp sites/apps.txt "$SRC/apps.txt.orig"
grep -vx 'suite' sites/apps.txt > "$SRC/apps.txt.no-suite" || true
cp "$SRC/apps.txt.no-suite" sites/apps.txt
"$BENCH_BIN" --site "$SITE" migrate
rc=$?
cp "$SRC/apps.txt.orig" sites/apps.txt
[ "$rc" -eq 0 ] || exit "$rc"
echo "== post-deploy checks"
"$BENCH_BIN" --site "$SITE" execute frappe.ping || exit 1
env/bin/python - "$SITE" <<'PY' || exit 1
import sys, frappe, json
frappe.init(site=sys.argv[1], sites_path="sites"); frappe.connect()
cfg = frappe.get_doc("HO Tenant Settings")
print("tenant_id:", cfg.tenant_id, "config_version:", cfg.config_version)
enabled = json.loads(cfg.enabled_apps) if isinstance(cfg.enabled_apps, str) else (cfg.enabled_apps or [])
print("enabled_apps:", enabled)
assert "mail" not in enabled, "mail must be excluded from enabled_apps"
print("UPGRADE REHEARSAL: PASS")
PY
echo "== delete scratch"
"$BENCH_BIN" drop-site "$SITE" --force --no-backup --db-root-username root --db-root-password "$DB_ROOT_PASSWORD"
[ ! -d "sites/$SITE" ] && echo "scratch deleted"
