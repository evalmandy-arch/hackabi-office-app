#!/usr/bin/env bash
# Restore an encrypted Home Office archive onto a scratch bench and prove that a
# stored encrypted field decrypts with the restored site's encryption_key.
#
# Usage:
#   scripts/restore_proof.sh <archive.age> <age-key-file> [expected-secret]
#
# The scratch site is dropped at the end. Nothing on the VPS is touched.
set -euo pipefail

ARCHIVE=${1:?usage: restore_proof.sh <archive.age> <age-key-file> [expected-secret]}
AGE_KEY=${2:?usage: restore_proof.sh <archive.age> <age-key-file> [expected-secret]}
EXPECTED=${3:-}

BENCH=${SCRATCH_BENCH:-$HOME/.cache/ho-verify/frappe-bench}
BENCH_BIN=${SCRATCH_BENCH_BIN:-$HOME/.cache/ho-verify/venv/bin/bench}
MARIADB_SOCKET=${MARIADB_SOCKET:-$HOME/.cache/ho-verify/mariadb.sock}
MARIADB_TCP_HOST=${MARIADB_TCP_HOST:-}
DB_ROOT_PASSWORD=${DB_ROOT_PASSWORD:-t0-verify}
SRC=$(mktemp -d)
if [ -n "$MARIADB_TCP_HOST" ]; then
  DB_ARGS=(-h "$MARIADB_TCP_HOST" -P "${MARIADB_TCP_PORT:-3306}" -u root -p"$DB_ROOT_PASSWORD")
else
  DB_ARGS=(--socket="$MARIADB_SOCKET" -u root -p"$DB_ROOT_PASSWORD")
fi
SITE=restore-proof.internal
trap 'rm -rf "$SRC"' EXIT

age -d -i "$AGE_KEY" -o - "$ARCHIVE" | tar xf - -C "$SRC"
echo "== archive members"
ls -la "$SRC"

dbfile=$(find "$SRC" -maxdepth 1 -name '*-database.sql.gz' | head -1)
[ -n "$dbfile" ] || { echo "no database dump in archive" >&2; exit 1; }
encryption_key=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['encryption_key'])" "$SRC/site_config.json")
[ -n "$encryption_key" ] || { echo "no encryption_key in site_config.json" >&2; exit 1; }

cd "$BENCH"
if [ ! -d "sites/$SITE" ]; then
  "$BENCH_BIN" new-site "$SITE" --db-root-username root --db-root-password "$DB_ROOT_PASSWORD" \
    --admin-password restore-proof --no-mariadb-socket
fi
dbname=$(env/bin/python -c "import json;print(json.load(open('sites/$SITE/site_config.json'))['db_name'])")
dbuser=$(env/bin/python -c "import json;print(json.load(open('sites/$SITE/site_config.json'))['db_user'])")
dbpassword=$(env/bin/python -c "import json;print(json.load(open('sites/$SITE/site_config.json'))['db_password'])")

mariadb "${DB_ARGS[@]}" -e \
  "CREATE USER IF NOT EXISTS \`$dbuser\`@'%' IDENTIFIED BY '$dbpassword'; DROP DATABASE IF EXISTS \`$dbname\`; CREATE DATABASE \`$dbname\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON \`$dbname\`.* TO \`$dbuser\`@'%'; FLUSH PRIVILEGES;"
zcat "$dbfile" | mariadb "${DB_ARGS[@]}" "$dbname"

for tarball in "$SRC"/*-files.tar "$SRC"/*-private-files.tar; do
  [ -f "$tarball" ] || continue
  case "$tarball" in *-private-files.tar) dest="sites/$SITE/private/files";; *) dest="sites/$SITE/public/files";; esac
  mkdir -p "$dest"
  tar xf "$tarball" -C "$dest"
done

echo "== verify restored site"
"$BENCH_BIN" --site "$SITE" execute frappe.ping
"$BENCH_BIN" --site "$SITE" execute frappe.db.count --args '["User"]'
"$BENCH_BIN" --site "$SITE" execute frappe.db.count --args '["File"]'

echo "== decrypt one stored encrypted field with restored encryption_key"
where='encrypted=1'
if [ -n "${PLANTED_NAME:-}" ]; then
  where="encrypted=1 AND name='${PLANTED_NAME}'"
fi
row=$(mariadb "${DB_ARGS[@]}" "$dbname" -N -B -e \
  "SELECT doctype, name, fieldname, password FROM \`__Auth\` WHERE $where ORDER BY name LIMIT 1;")
[ -n "$row" ] || { echo "no encrypted __Auth row found" >&2; exit 1; }
python3 - "$encryption_key" "$EXPECTED" <<'PY' "$row"
import sys
from cryptography.fernet import Fernet
key, expected = sys.argv[1], sys.argv[2]
doctype, name, fieldname, token = sys.argv[3].split('\t', 3)
plaintext = Fernet(key.encode()).decrypt(token.encode()).decode()
print(f"decrypted {doctype}.{name}.{fieldname}: length={len(plaintext)}")
if expected:
    assert plaintext == expected, "decrypted field does not match planted secret"
    print("planted secret matches: True")
PY

echo "== delete the scratch site"
"$BENCH_BIN" drop-site "$SITE" --force --no-backup --db-root-username root --db-root-password "$DB_ROOT_PASSWORD"
[ ! -d "sites/$SITE" ] && echo "scratch deleted"
