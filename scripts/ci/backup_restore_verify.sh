#!/usr/bin/env bash
# Backups CI proof on a seeded scratch stack:
#   - plant a known Fernet-encrypted secret in __Auth
#   - run bench backup --with-files, stream tar into age, delete plaintext
#   - restore onto a second scratch site with scripts/restore_proof.sh
#   - assert the planted secret decrypts with the restored encryption_key
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$ROOT" || exit 1
# Self-contained step/summary helpers (scripts/ci/lib.sh is added by a later branch).
RESULTS_FILE=$(mktemp)
require() { command -v "$1" >/dev/null 2>&1 || { echo "missing required command: $1" >&2; return 1; }; }
step() {
  local name=$1 start=$SECONDS rc
  shift
  echo "::group::$name"
  "$@"
  rc=$?
  echo "::endgroup::"
  if [ "$rc" -eq 0 ]; then
    printf 'PASS\t%s\t%ss\n' "$name" "$((SECONDS - start))" | tee -a "$RESULTS_FILE"
  else
    printf 'FAIL\t%s\t%ss\trc=%s\n' "$name" "$((SECONDS - start))" "$rc" | tee -a "$RESULTS_FILE"
  fi
  return $rc
}
summary() {
  local rc=0
  echo "### Verification summary"
  while IFS=$'\t' read -r status name time; do
    echo "| $name | $status $time |"
    [ "$status" = PASS ] || rc=1
  done < "$RESULTS_FILE"
  [ "$rc" -eq 0 ] && echo "overall: PASS" || echo "overall: FAIL"
  return $rc
}

FRAPPE_SHA=${FRAPPE_SHA:-d55593311f2767abf58c3ed588f69f0a24b249d8}
BENCH_DIR=${BENCH_DIR:-$ROOT/frappe-bench}
PYTHON=${PYTHON:-python}
SITE=${SITE:-backupseed.internal}
DB_HOST=${DB_HOST:-127.0.0.1}
DB_PORT=${DB_PORT:-3306}
DB_ROOT_USERNAME=${DB_ROOT_USERNAME:-root}
DB_ROOT_PASSWORD=${DB_ROOT_PASSWORD:-t0-verify}
REDIS_URL=${REDIS_URL:-redis://127.0.0.1:6379}
PLANTED_NAME=CI-Planted-Secret
PLANTED_VALUE=ho-backup-proof-2026

WORK=$(mktemp -d)
trap 'rm -rf "$WORK" "$RESULTS_FILE"' EXIT

install_frappe() {
  require git || return 1
  require "$PYTHON" || return 1
  require age || return 1
  require age-keygen || return 1
  if [ ! -d /tmp/frappe/.git ]; then
    local attempt
    for attempt in 1 2 3; do
      rm -rf /tmp/frappe
      mkdir -p /tmp/frappe
      if git -C /tmp/frappe init --quiet &&
        git -C /tmp/frappe remote add origin https://github.com/frappe/frappe &&
        git -C /tmp/frappe -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 \
          fetch --quiet --depth 1 origin "$FRAPPE_SHA" &&
        git -C /tmp/frappe checkout --quiet FETCH_HEAD; then
        break
      fi
      echo "frappe fetch failed (attempt $attempt), retrying"
      sleep 10
    done
  fi
  test "$(git -C /tmp/frappe rev-parse HEAD)" = "$FRAPPE_SHA" || return 1
  "$PYTHON" -m pip install --upgrade pip || return 1
  "$PYTHON" -m pip install frappe-bench cryptography || return 1
  if [ ! -d "$BENCH_DIR" ]; then
    bench init --skip-assets --skip-redis-config-generation \
      --frappe-path /tmp/frappe --python "$PYTHON" "$BENCH_DIR" || return 1
  fi
  local bench
  bench="$(dirname "$(command -v "$PYTHON")")/bench"
  [ -x "$bench" ] || bench=$(command -v bench)
  echo "$bench" > "$BENCH_DIR/.bench-bin"
}

bench_bin() {
  if [ -f "$BENCH_DIR/.bench-bin" ]; then cat "$BENCH_DIR/.bench-bin"; else command -v bench; fi
}

configure_bench() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    "$bench" set-config -g db_host "$DB_HOST" &&
      "$bench" set-config -gp db_port "$DB_PORT" &&
      "$bench" set-config -g redis_cache "$REDIS_URL" &&
      "$bench" set-config -g redis_queue "$REDIS_URL" &&
      "$bench" set-config -g redis_socketio "$REDIS_URL"
  )
}

new_site() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    [ -d "sites/$SITE" ] && exit 0
    "$bench" new-site "$SITE" --db-root-username "$DB_ROOT_USERNAME" \
      --db-root-password "$DB_ROOT_PASSWORD" \
      --admin-password t0-verify --no-mariadb-socket
  )
}

db_args=(-h "$DB_HOST" -P "$DB_PORT" -u "$DB_ROOT_USERNAME" -p"$DB_ROOT_PASSWORD")

plant_secret() {
  "$PYTHON" - "$BENCH_DIR/sites/$SITE/site_config.json" "$PLANTED_VALUE" > "$WORK/plant.sql" <<'PY'
import json, sys
from cryptography.fernet import Fernet
conf = json.load(open(sys.argv[1]))
key = conf.get("encryption_key")
if not key:
    key = Fernet.generate_key().decode()
    conf["encryption_key"] = key
    json.dump(conf, open(sys.argv[1], "w"), indent=1)
token = Fernet(key.encode()).encrypt(sys.argv[2].encode()).decode()
print("DELETE FROM `__Auth` WHERE doctype='Email Account' AND name='CI-Planted-Secret';")
print(f"INSERT INTO `__Auth` (doctype, name, fieldname, password, encrypted) VALUES ('Email Account', 'CI-Planted-Secret', 'password', '{token}', 1);")
PY
  local dbname
  dbname=$("$PYTHON" -c "import json;print(json.load(open('$BENCH_DIR/sites/$SITE/site_config.json'))['db_name'])")
  mariadb "${db_args[@]}" "$dbname" < "$WORK/plant.sql" || return 1
  echo "planted secret in $dbname.__Auth (name=$PLANTED_NAME)"
}

file_of() {
  awk -F': ' -v key="$1" '$0 ~ "^" key "[[:space:]]*:" {print $2; exit}' < "$WORK/backup.out" \
    | awk '{print $1}' | xargs -r basename
}

encrypted_backup() {
  local bench stage backupdir
  bench=$(bench_bin)
  (
    cd "$BENCH_DIR" || exit 1
    "$bench" --site "$SITE" backup --with-files > "$WORK/backup.out" 2>&1 || { cat "$WORK/backup.out"; exit 1; }
  )
  backupdir="$BENCH_DIR/sites/$SITE/private/backups"
  stage=$(mktemp -d)
  for f in "$(file_of Database)" "$(file_of Public)" "$(file_of Private)" "$(file_of Config)"; do
    [ -n "$f" ] && cp "$backupdir/$f" "$stage/$f" || { echo "missing backup file $f"; return 1; }
  done
  cp "$BENCH_DIR/sites/$SITE/site_config.json" "$stage/site_config.json"
  age-keygen -o "$WORK/key" > "$WORK/pub.txt" 2>&1
  pub=$(grep -im1 'public key:' "$WORK/pub.txt" | awk '{print $NF}')
  [ -n "$pub" ] || { echo "no age public key"; return 1; }
  # Stream tar straight into age: no plaintext tarball exists.
  tar -C "$stage" -cf - . | age -r "$pub" -o "$WORK/archive.age" - || return 1
  rm -rf "$stage"
  find "$backupdir" -maxdepth 1 -type f -delete
  echo "encrypted archive: $(wc -c < "$WORK/archive.age") bytes; bench plaintext deleted"
}

step install_frappe install_frappe
step configure_bench configure_bench
step new_site new_site
step plant_secret plant_secret
step encrypted_backup encrypted_backup
step restore_proof env PLANTED_NAME="$PLANTED_NAME" MARIADB_TCP_HOST="$DB_HOST" MARIADB_TCP_PORT="$DB_PORT" \
  SCRATCH_BENCH="$BENCH_DIR" SCRATCH_BENCH_BIN="$(bench_bin)" DB_ROOT_PASSWORD="$DB_ROOT_PASSWORD" \
  bash "$ROOT/scripts/restore_proof.sh" "$WORK/archive.age" "$WORK/key" "$PLANTED_VALUE"
summary
