#!/usr/bin/env bash
# Nightly encrypted backup of the Home Office site on the VPS.
#
# Runs bench backup --with-files for the site, adds site_config.json, streams
# tar straight into age (no plaintext tarball on disk), deletes the plaintext
# files bench produced, and keeps 7 daily + 4 weekly encrypted archives.
#
# Install: /etc/cron.d/home-office-backup (see docs/OPS_INSTALL.md)
# Removal: rm -f /etc/cron.d/home-office-backup /var/backups/home-office -rf
set -euo pipefail

CONTAINER=${HO_CONTAINER:-home-office-office-backend-1}
SITE=${HO_SITE:-office.internal}
SITE_DIR=${HO_SITE_DIR:-/home/frappe/frappe-bench/sites/$SITE}
BACKUP_SUBDIR=${HO_BACKUP_SUBDIR:-/home/frappe/frappe-bench/sites/$SITE/private/backups}
AGE=${HO_AGE_BIN:-/usr/local/bin/age}
AGE_PUB=${HO_BACKUP_PUBLIC_KEY:-age1s9ayddpazndwd04y3q5fchwmta396aa6rsymph2x4ntafxa89yds0z3zf7}
BASE=${HO_BACKUP_DIR:-/var/backups/home-office}
DAILY="$BASE/daily"
WEEKLY="$BASE/weekly"
LOG=${HO_BACKUP_LOG:-/var/log/home-office-backup.log}

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
DOW=$(date -u +%u) # 7 = Sunday
ARCHIVE="$DAILY/home-office-$STAMP.age"
trap 'rm -rf "${STAGE:-}" "${ARCHIVE}.tmp"' EXIT

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$LOG"; }
die() { log "ERROR: $*"; exit 1; }

[ -x "$AGE" ] || die "age is not installed at $AGE"
mkdir -p "$DAILY" "$WEEKLY"

log "starting bench backup --with-files for $SITE in $CONTAINER"
output=$(docker exec "$CONTAINER" bench --site "$SITE" backup --with-files 2>&1) || {
  log "$output"
  die "bench backup failed"
}
log "$output"

file_of() {
  awk -F': ' -v key="$1" '$0 ~ "^" key "[[:space:]]*:" {print $2; exit}' <<<"$output" \
    | awk '{print $1}' | xargs -r basename
}
db=$(file_of 'Database')
pub=$(file_of 'Public')
priv=$(file_of 'Private')
cfg=$(file_of 'Config')
[ -n "$db" ] && [ -n "$pub" ] && [ -n "$priv" ] || die "could not parse bench backup filenames"

STAGE=$(mktemp -d)
for f in "$db" "$pub" "$priv" "$cfg"; do
  [ -n "$f" ] && docker cp "$CONTAINER:$BACKUP_SUBDIR/$f" "$STAGE/$f" || die "docker cp failed for $f"
done
docker exec "$CONTAINER" cat "$SITE_DIR/site_config.json" > "$STAGE/site_config.json" \
  || die "could not read site_config.json"

{
  echo "created_at_utc=$STAMP"
  echo "site=$SITE"
  echo "container=$CONTAINER"
  ( cd "$STAGE" && sha256sum ./* )
} > "$STAGE/MANIFEST.txt"

# Stream the plaintext files straight into age: no plaintext tarball exists.
tar -C "$STAGE" -cf - . | "$AGE" -r "$AGE_PUB" -o "$ARCHIVE.tmp" - 2>>"$LOG" \
  || die "age encryption failed"
[ -s "$ARCHIVE.tmp" ] || die "encrypted archive is empty"
head -c 21 "$ARCHIVE.tmp" | grep -qF 'age-encryption.org/v1' || die "missing age header"
mv "$ARCHIVE.tmp" "$ARCHIVE"

# Delete bench's plaintext backups only after the encrypted archive is valid.
docker exec "$CONTAINER" rm -f \
  "$BACKUP_SUBDIR/$db" "$BACKUP_SUBDIR/$pub" "$BACKUP_SUBDIR/$priv" \
  ${cfg:+"$BACKUP_SUBDIR/$cfg"} \
  || die "could not remove bench plaintext backups"

log "encrypted archive: $ARCHIVE ($(wc -c < "$ARCHIVE") bytes); bench plaintext removed"

if [ "$DOW" = "7" ]; then
  cp "$ARCHIVE" "$WEEKLY/$(basename "$ARCHIVE")"
  log "weekly copy kept"
fi

# Retention: newest 7 daily, newest 4 weekly (stamp sorts chronologically).
find "$DAILY" -maxdepth 1 -type f -name 'home-office-*.age' | sort | head -n -7 | xargs -r rm -f
find "$WEEKLY" -maxdepth 1 -type f -name 'home-office-*.age' | sort | head -n -4 | xargs -r rm -f
log "retention: daily=$(find "$DAILY" -name 'home-office-*.age' | wc -l) weekly=$(find "$WEEKLY" -name 'home-office-*.age' | wc -l)"
