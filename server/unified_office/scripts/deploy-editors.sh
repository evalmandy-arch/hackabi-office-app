#!/bin/bash
# Deploys editor bundles (the CI artifact `editor-bundles`) into the running site.
#
# Usage: deploy-editors.sh <editors.tgz>
#   editors.tgz: gzip of a dir holding `docx/` (and later `sheets/`, `slides/`)
#                at its root - tar czf editors.tgz -C editor-bundles .
#
# WHERE FILES GO
#   The shell loads /assets/suite/unified/docx/editor.js. Frappe's asset route
#   resolves `/assets/...` under sites/assets, so the file on disk is:
#       /home/frappe/frappe-bench/sites/assets/suite/unified/docx/editor.js
#
# WHY BOTH CONTAINERS
#   sites/assets is a symlink into the image layer, not the shared volume. A
#   docker cp into the backend alone leaves nginx (frappe-frontend-1) answering
#   404 for every asset the HTML references. See deploy-assets.sh for the full
#   explanation; the same rule applies here.
set -u
export PATH="/usr/bin:/bin"

BENCH=/home/frappe/frappe-bench
ASSETS=$BENCH/sites/assets
TARBALL="${1:-}"

[ -n "$TARBALL" ] && [ -f "$TARBALL" ] || { echo "usage: $0 <editors.tgz>"; exit 2; }

echo "== unpack =="
rm -rf /root/editors-upload && mkdir -p /root/editors-upload
tar xzf "$TARBALL" -C /root/editors-upload
ls /root/editors-upload

echo "== containers =="
C_BACKEND=$(docker ps --format '{{.Names}}' | grep -m1 -E 'backend' || true)
C_FRONTEND=$(docker ps --format '{{.Names}}' | grep -m1 -E 'frontend' || true)
echo "backend:  ${C_BACKEND:-none}"
echo "frontend: ${C_FRONTEND:-none}"
[ -n "${C_BACKEND:-}" ] || { echo "no backend container found"; exit 1; }

for c in "$C_BACKEND" "$C_FRONTEND"; do
  docker exec -u 0 "$c" test -d "$ASSETS" || { echo "$ASSETS missing in $c"; exit 1; }
done

copy_tree() {
  local src=$1 dest=$2 label=$3 c
  for c in "$C_BACKEND" "$C_FRONTEND"; do
    [ -n "${c:-}" ] || continue
    echo "   $label -> $c:$ASSETS/$dest"
    docker exec -u 0 "$c" mkdir -p "$ASSETS/$dest" || return 1
    docker cp "$src/." "$c:$ASSETS/$dest/" || return 1
    docker exec -u 0 "$c" chmod -R a+rX "$ASSETS/$dest" || return 1
  done
}

echo "== bundles =="
for dir in /root/editors-upload/*/; do
  name=$(basename "$dir")
  [ "$name" = "build-info.txt" ] && continue
  [ -f "$dir/editor.js" ] || { echo "   skipping $name (no editor.js)"; continue; }
  echo "   $name: $(find "$dir" -type f | wc -l) files, $(du -sh "$dir" | cut -f1)"
  copy_tree "$dir" "suite/unified/$name" "$name bundle" || exit 1
done

echo "== verify =="
for c in "$C_BACKEND" "$C_FRONTEND"; do
  [ -n "${c:-}" ] || continue
  printf '   %s: ' "$c"
  docker exec -u 0 "$c" sh -lc "test -f $ASSETS/suite/unified/docx/editor.js && echo 'docx editor.js present' || echo 'docx editor.js MISSING'"
done

echo "== clear cache =="
docker exec "$C_BACKEND" sh -lc "cd $BENCH && bench --site all clear-cache" 2>&1 | tail -3
echo done
