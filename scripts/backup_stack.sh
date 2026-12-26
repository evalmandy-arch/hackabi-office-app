#!/usr/bin/env bash
# Backup and restore for the Home Office stack.
#
# Backs up, from a running stack:
#   - every MariaDB database (the site database and system schema)
#   - the sites volume (site_config.json, private/public files, assets manifest)
#   - mail data (the mail service volume), when one is configured
#   - a manifest with sizes and sha256 checksums
# and (optionally) uploads the archive off-host with rclone.
#
# Restore is always into a TARGET that is not the live stack unless --force is
# given; --test-restore restores into a scratch bench and runs frappe.ping.
#
# Review first: this script has NOT been run against the VPS.
#
# Usage:
#   scripts/backup_stack.sh backup [--offhost]
#   scripts/backup_stack.sh restore <archive.tar.gz> --target-dir DIR [--force]
#   scripts/backup_stack.sh test-restore <archive.tar.gz>
#
# Environment (from the stack's .env unless set):
#   STACK_DIR   stack directory with docker-compose.yml and .env (/opt/home-office)
#   BACKUP_DIR  where archives are written (${STACK_DIR}/backups)
#   RCLONE_REMOTE  rclone remote:path for the off-host copy (e.g. b2:home-office)
#   MAIL_VOLUME  mail data volume name (optional)
#   SCRATCH_BENCH  an existing scratch bench for test-restore
set -euo pipefail

STACK_DIR=${STACK_DIR:-/opt/home-office}
BACKUP_DIR=${BACKUP_DIR:-$STACK_DIR/backups}
COMPOSE="docker compose --project-directory $STACK_DIR -f $STACK_DIR/docker-compose.yml"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)

die() { echo "error: $*" >&2; exit 1; }
note() { echo "== $*"; }

load_env() {
  [ -f "$STACK_DIR/.env" ] || die "no $STACK_DIR/.env"
  set -a
  # shellcheck disable=SC1091
  . "$STACK_DIR/.env"
  set +a
}

stack_service() { # $1 service name, prints the container id or fails
  $COMPOSE ps -q "$1" | head -1
}

backup() {
  local offhost=${1:-}
  load_env
  [ -n "${DB_ROOT_PASSWORD:-}" ] || die "DB_ROOT_PASSWORD is not set in $STACK_DIR/.env"
  local db
  db=$(stack_service db)
  [ -n "$db" ] || die "the db service is not running"
  mkdir -p "$BACKUP_DIR"
  local work
  work=$(mktemp -d)
  trap 'rm -rf "$work"' RETURN

  note "database"
  docker exec "$db" mariadb-dump -uroot -p"$DB_ROOT_PASSWORD" \
    --all-databases --single-transaction --routines --events \
    > "$work/database.sql"
  test -s "$work/database.sql" || die "the database dump is empty"

  note "sites volume (files, site_config.json)"
  docker run --rm --volumes-from "$(stack_service office-backend)" \
    -v "$work:/backup" alpine:3 \
    tar czf /backup/sites.tgz -C /home/frappe/frappe-bench sites

  if [ -n "${MAIL_VOLUME:-}" ]; then
    note "mail data ($MAIL_VOLUME)"
    docker run --rm -v "$MAIL_VOLUME:/mail:ro" -v "$work:/backup" alpine:3 \
      tar czf /backup/mail.tgz -C /mail .
  else
    note "mail data: MAIL_VOLUME is not set, skipping"
  fi

  note "manifest"
  {
    echo "created_at=$STAMP"
    echo "stack=$STACK_DIR"
    echo "image=$HO_IMAGE"
    echo "mail_volume=${MAIL_VOLUME:-none}"
    ( cd "$work" && sha256sum ./* )
  } > "$work/manifest.txt"
  cat "$work/manifest.txt"

  local archive="$BACKUP_DIR/home-office-$STAMP.tar.gz"
  tar czf "$archive" -C "$work" .
  echo "archive: $archive ($(wc -c < "$archive") bytes)"

  if [ "$offhost" = "--offhost" ]; then
    [ -n "${RCLONE_REMOTE:-}" ] || die "RCLONE_REMOTE is not set"
    command -v rclone >/dev/null || die "rclone is not installed"
    note "off-host upload to $RCLONE_REMOTE"
    rclone copy "$archive" "$RCLONE_REMOTE" --checksum
    rclone ls "$RCLONE_REMOTE" | grep -F "$(basename "$archive")" || die "upload not visible at the remote"
  fi
}

restore() {
  local archive=$1 target=$2 force=${3:-}
  [ -f "$archive" ] || die "no archive $archive"
  if [ "$target" = "$STACK_DIR" ] && [ "$force" != "--force" ]; then
    die "refusing to restore over the live stack without --force"
  fi
  load_env
  local work
  work=$(mktemp -d)
  trap 'rm -rf "$work"' RETURN
  tar xzf "$archive" -C "$work"
  ( cd "$work" && sha256sum -c manifest.txt --ignore-missing ) || die "checksum mismatch"

  note "database into $target"
  local db
  db=$(docker compose --project-directory "$target" -f "$target/docker-compose.yml" ps -q db | head -1)
  [ -n "$db" ] || die "no db service in $target"
  docker exec -i "$db" mariadb -uroot -p"$DB_ROOT_PASSWORD" < "$work/database.sql"

  note "sites volume into $target"
  docker run --rm -v "$work:/backup:ro" \
    --volumes-from "$(docker compose --project-directory "$target" -f "$target/docker-compose.yml" ps -q office-backend | head -1)" \
    alpine:3 tar xzf /backup/sites.tgz -C /home/frappe/frappe-bench

  if [ -f "$work/mail.tgz" ] && [ -n "${MAIL_VOLUME:-}" ]; then
    note "mail data into $MAIL_VOLUME"
    docker run --rm -v "$MAIL_VOLUME:/mail" -v "$work:/backup:ro" alpine:3 tar xzf /backup/mail.tgz -C /mail
  fi
  note "restore finished; start the services and verify before switching traffic"
}

test_restore() {
  local archive=$1
  [ -n "${SCRATCH_BENCH:-}" ] || die "SCRATCH_BENCH is not set (an existing scratch bench)"
  local scratch
  scratch=$(mktemp -d)
  trap 'rm -rf "$scratch"' RETURN
  tar xzf "$archive" -C "$scratch"
  ( cd "$scratch" && sha256sum -c manifest.txt --ignore-missing ) || die "checksum mismatch"
  note "restoring into the scratch bench $SCRATCH_BENCH"
  tar xzf "$scratch/sites.tgz" -C "$SCRATCH_BENCH" --strip-components=2
  "$SCRATCH_BENCH/env/bin/python" - <<'PY'
import frappe

frappe.init(site="t0test.internal", sites_path="sites")
frappe.connect()
print("restored database responds:", frappe.db.sql("select 1")[0][0] == 1)
PY
  note "test restore finished (the scratch bench was modified, not the live stack)"
}

case "${1:-}" in
  backup) shift; backup "${1:-}" ;;
  restore) shift; [ $# -ge 3 ] || die "usage: restore <archive> --target-dir DIR [--force]"; restore "$1" "$3" "${4:-}" ;;
  test-restore) shift; test_restore "$1" ;;
  *) sed -n '2,30p' "$0" ;;
esac
