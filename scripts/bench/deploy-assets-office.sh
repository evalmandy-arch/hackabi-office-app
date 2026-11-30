#!/bin/bash
# Deploys the built SPA (and the DOCX editor bundle) into the running site.
#
# Usage: deploy-assets.sh [spa-tarball]
#   spa-tarball: gzip of a dir holding `frontend/` and `suite.html`
#                (tar czf spa.tgz -C <staging> .) — the CI artifact `suite-spa`.
#
# Files land in sites/assets/suite/frontend (both containers: nginx and the
# backend each keep their own copy). Old hashed assets are pruned on deploy so
# a release never leaves previous builds — including removed editors — on the
# server or in a cached service worker's reach.
set -u
export PATH="/usr/bin:/bin"

BUNDLE=/root/suite/public/unified/docx
BENCH=/home/frappe/frappe-bench
ASSETS=$BENCH/sites/assets

echo "== containers =="
C_BACKEND=${TARGET_BACKEND:-office-backend-1}
C_FRONTEND=${TARGET_FRONTEND:-office-frontend-1}
echo "backend:  ${C_BACKEND:-none}"
echo "frontend: ${C_FRONTEND:-none}"
[ -n "${C_BACKEND:-}" ] || { echo "no backend container found"; exit 1; }
[ -n "${C_FRONTEND:-}" ] || { echo "no frontend container found"; exit 1; }

for c in "$C_BACKEND" "$C_FRONTEND"; do
  docker exec -u 0 "$c" test -d "$ASSETS" || { echo "$ASSETS missing in $c"; exit 1; }
done

# copy_tree <host dir> <path under sites/assets> <label>
copy_tree() {
  local src=$1 dest=$2 label=$3 c
  for c in "$C_BACKEND" "$C_FRONTEND"; do
    echo "   $label -> $c:$ASSETS/$dest"
    docker exec -u 0 "$c" mkdir -p "$ASSETS/$dest" || return 1
    docker cp "$src/." "$c:$ASSETS/$dest/" || return 1
    docker exec -u 0 "$c" chown -R 1000:0 "$ASSETS/$dest" 2>/dev/null \
      || echo "   (chown skipped on $c; files are root-owned and world-readable)"
  done
}

echo "== editor bundle =="
if [ -d "$BUNDLE" ]; then
  echo "   $(ls "$BUNDLE" | wc -l) entries, $(du -sh "$BUNDLE" | cut -f1)"
  copy_tree "$BUNDLE" suite/unified/docx "docx bundle"
else
  echo "   WARNING: no bundle at $BUNDLE (Writer's DOCX entry point would 404)"
fi

if [ $# -ge 1 ] && [ -f "$1" ]; then
  echo "== SPA =="
  rm -rf /root/spa-upload && mkdir -p /root/spa-upload
  # Validate completely BEFORE touching the deployed assets. A download that
  # timed out mid-transfer used to pass a partial tar and wipe the live build.
  tar tzf "$1" >/dev/null 2>&1 || { echo "tarball is truncated or corrupt; nothing deployed" >&2; exit 1; }
  tar xzf "$1" -C /root/spa-upload || { echo "tarball failed to unpack; nothing deployed" >&2; exit 1; }
  SRC=/root/spa-upload/frontend
  [ -d "$SRC" ] || { echo "tarball has no frontend/"; exit 1; }
  [ -f /root/spa-upload/suite.html ] || { echo "tarball has no suite.html"; exit 1; }
  [ -f /root/spa-upload/service-worker.js ] || { echo "tarball has no service-worker.js"; exit 1; }
  COUNT=$(find "$SRC" -type f | wc -l)
  [ "$COUNT" -gt 100 ] || { echo "only $COUNT asset files; refusing to deploy a partial build" >&2; exit 1; }
  echo "   $COUNT files"

  # Keep only the assets reachable from this release's entry chunk. This also
  # cleans tarballs produced before the build-time asset prune was added.
  python3 - "$SRC" <<'PY'
import os, re, sys
root = sys.argv[1]
assets = os.path.join(root, "assets")
shell = os.path.join(os.path.dirname(root), "suite.html")
if not os.path.isdir(assets):
    sys.exit(0)
text = ""
if os.path.isfile(shell):
    with open(shell, encoding="utf-8", errors="ignore") as f:
        text = f.read()
m = re.search(r"assets/(index-[A-Za-z0-9_-]+\.js)", text)
if not m:
    print("   no entry chunk found; keeping assets as-is")
    sys.exit(0)
entry = m.group(1)
# Refuse to replace a live build with a staging tree that cannot serve the
# shell. This is the guard against the white-screen deploy.
shell_refs = set(re.findall(r"assets/([A-Za-z0-9._-]+\.(?:js|css|png|svg|woff2?|ico))", text))
missing = sorted(ref for ref in shell_refs if not os.path.isfile(os.path.join(assets, ref)))
if missing:
    raise SystemExit("staged build is missing shell assets: " + ", ".join(missing))
pattern = re.compile(r"[A-Za-z0-9._-]+\.(?:js|css|woff2?|png|svg|ico|json)")
# The shell itself preloads chunks (Vue runtime, CSS, hash helpers) that may
# never appear in the entry's import graph. Seeding only the entry used to
# delete them and leave the app with a blank screen.
keep = set(ref for ref in pattern.findall(text) if os.path.isfile(os.path.join(assets, ref)))
keep.add(entry)
queue = list(keep)
while queue:
    name = queue.pop()
    path = os.path.join(assets, name)
    if not os.path.isfile(path):
        continue
    with open(path, encoding="utf-8", errors="ignore") as f:
        body = f.read()
    for ref in set(pattern.findall(body)):
        if ref in keep or not os.path.isfile(os.path.join(assets, ref)):
            continue
        keep.add(ref)
        queue.append(ref)
removed = 0
for name in os.listdir(assets):
    path = os.path.join(assets, name)
    if os.path.isfile(path) and name not in keep:
        os.remove(path)
        removed += 1
print("   pruned %d unreferenced asset files" % removed)
PY

  # Replace, not merge: a stale hashed file must not survive to be served to a
  # browser that still has an old service worker.
  for c in "$C_BACKEND" "$C_FRONTEND"; do
    docker exec -u 0 "$c" rm -rf "$ASSETS/suite/frontend/assets" || exit 1
  done
  echo "   $(find "$SRC" -type f | wc -l) files after prune"
  copy_tree "$SRC" suite/frontend "spa" || { echo "SPA copy failed"; exit 1; }

  # The shell HTML is a Jinja template the backend renders, so it belongs in the
  # app, not in the asset tree.
  SHELL_HTML=$(docker exec -u 0 "$C_BACKEND" sh -lc "find $BENCH/apps/suite -maxdepth 3 -name suite.html 2>/dev/null | head -1")
  if [ -n "${SHELL_HTML:-}" ] && [ -f /root/spa-upload/suite.html ]; then
    echo "   shell html -> $C_BACKEND:$SHELL_HTML"
    docker cp /root/spa-upload/suite.html "$C_BACKEND:$SHELL_HTML" || exit 1
    docker exec -u 0 "$C_BACKEND" chown 1000:0 "$SHELL_HTML" 2>/dev/null || true
  else
    echo "   WARNING: no suite.html to place (SHELL_HTML='${SHELL_HTML:-}')"
  fi

  # The worker is served from the app's www/ directory, not from assets. Ship
  # it with the shell or the new registration URL would keep serving the old
  # worker and its cached router chunks.
  if [ -f /root/spa-upload/service-worker.js ]; then
    for c in "$C_BACKEND" "$C_FRONTEND"; do
      SW_PATH=$(docker exec -u 0 "$c" sh -lc "find $BENCH/apps/suite -maxdepth 3 -path '*/www/service-worker.js' 2>/dev/null | head -1")
      [ -n "${SW_PATH:-}" ] || continue
      echo "   service worker -> $c:$SW_PATH"
      docker cp /root/spa-upload/service-worker.js "$c:$SW_PATH" || exit 1
      docker exec -u 0 "$c" chown 1000:0 "$SW_PATH" 2>/dev/null || true
    done
  else
    echo "   WARNING: no service-worker.js in the tarball"
  fi
fi

echo "== verify: the entry file every browser asks for =="
ENTRY=$(grep -o 'assets/index-[A-Za-z0-9_-]*\.js' /root/spa-upload/suite.html 2>/dev/null | head -1)
ENTRY=${ENTRY:-assets/index-CAhyDmzg.js}
echo "   entry: $ENTRY"
for c in "$C_BACKEND" "$C_FRONTEND"; do
  printf '   %s: ' "$c"
  docker exec -u 0 "$c" sh -lc "test -f $ASSETS/suite/frontend/$ENTRY && echo present || echo MISSING"
done

echo "== clear cache =="
docker exec "$C_BACKEND" sh -lc "cd $BENCH && bench --site all clear-cache" 2>&1 | tail -3
echo "done"
