#!/bin/bash
# Installs the OpenDoc engine static site into the running site (both containers).
set -u
export PATH="/usr/bin:/bin"

BENCH=/home/frappe/frappe-bench
ASSETS=$BENCH/sites/assets
TARBALL="${1:-}"
[ -n "$TARBALL" ] && [ -f "$TARBALL" ] || { echo "usage: $0 <opendoc.tgz>"; exit 2; }

echo "== unpack =="
rm -rf /root/opendoc-upload && mkdir -p /root/opendoc-upload
tar xzf "$TARBALL" -C /root/opendoc-upload
ls /root/opendoc-upload | head

echo "== containers =="
C_BACKEND=$(docker ps --format '{{.Names}}' | grep -m1 -E 'backend' || true)
C_FRONTEND=$(docker ps --format '{{.Names}}' | grep -m1 -E 'frontend' || true)
echo "backend:  ${C_BACKEND:-none}"
echo "frontend: ${C_FRONTEND:-none}"
[ -n "${C_BACKEND:-}" ] || { echo "no backend container found"; exit 1; }

for c in "$C_BACKEND" "$C_FRONTEND"; do
  docker exec -u 0 "$c" test -d "$ASSETS" || { echo "$ASSETS missing in $c"; exit 1; }
done

echo "== editor bundle =="
mkdir -p /root/opendoc-upload/opendoc 2>/dev/null || true
# tarball unpacks to `editor.html`, `src/`, `pkg/`, ... under one root
for dir in /root/opendoc-upload/*/; do
  name=$(basename "$dir")
  echo "   $name: $(find "$dir" -type f | wc -l) files, $(du -sh "$dir" | cut -f1)"
  for c in "$C_BACKEND" "$C_FRONTEND"; do
    docker exec -u 0 "$c" rm -rf "$ASSETS/suite/unified/opendoc" || exit 1
    docker exec -u 0 "$c" mkdir -p "$ASSETS/suite/unified/opendoc" || exit 1
    docker cp "$dir". "$c:$ASSETS/suite/unified/opendoc/" || exit 1
    docker exec -u 0 "$c" chmod -R a+rX "$ASSETS/suite/unified/opendoc" || exit 1
  done
done

echo "== verify =="
for c in "$C_BACKEND" "$C_FRONTEND"; do
  [ -n "${c:-}" ] || continue
  printf '   %s: ' "$c"
  docker exec -u 0 "$c" sh -lc "test -f $ASSETS/suite/unified/opendoc/editor.html && test -f $ASSETS/suite/unified/opendoc/pkg/casual_doc_wasm_bg.wasm && echo 'editor.html + wasm present' || echo 'MISSING'"
done

echo done
