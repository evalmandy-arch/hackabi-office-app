#!/bin/bash
# Daily backup of the opendoc-share room volume. Keep 7 days.
set -eu
SRC=/var/lib/opendoc-rooms
DEST=/home/ubuntu/backups/collab
mkdir -p "$DEST"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
tar czf "$DEST/rooms-$STAMP.tgz" -C "$(dirname "$SRC")" "$(basename "$SRC")"
find "$DEST" -name 'rooms-*.tgz' -mtime +7 -delete
echo "backed up $SRC to $DEST/rooms-$STAMP.tgz"
