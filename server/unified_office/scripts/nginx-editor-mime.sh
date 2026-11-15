#!/bin/bash
# nginx settings the OpenDoc engine needs, applied inside the running containers.
#
# Two things the Frappe nginx image does not do, both of which break or slow the
# owned editors:
#
#   1. `.mjs` has no entry in nginx's stock mime.types, so it falls back to
#      application/octet-stream and the browser refuses to load the editor's ES
#      module graph ("Failed to load module script ... MIME type of
#      application/octet-stream"). Fixed by `zz-mime-mjs.conf` in conf.d.
#   2. `application/wasm` is not in `gzip_types`, so the 28 MB engine downloads
#      uncompressed. Gzipped it is ~13 MB, and wasm streams through
#      `instantiateStreaming`, so the boot starts on the first chunks.
#
# Idempotent: safe on every deploy. The gzip_types edit lives in the container's
# generated frappe.conf, so re-run this after any container recreate.
set -u

MIME_SNIPPET="${MIME_SNIPPET:-/tmp/zz-mime-mjs.conf}"

for c in frappe-frontend-1 frappe-backend-1; do
  echo "== $c =="
  if ! docker exec -u 0 "$c" sh -lc 'test -f /etc/nginx/conf.d/frappe.conf'; then
    echo "   no frappe.conf (this container does not serve assets)"
    continue
  fi
  if [ -f "$MIME_SNIPPET" ]; then
    docker cp "$MIME_SNIPPET" "$c:/etc/nginx/conf.d/zz-mime-mjs.conf" >/dev/null
    echo "   mime: .mjs -> application/javascript"
  fi
  docker exec -i -u 0 "$c" python3 - <<'PY'
from pathlib import Path
import re

path = Path("/etc/nginx/conf.d/frappe.conf")
text = path.read_text()
match = re.search(r"gzip_types([^;]*);", text)
if not match:
    raise SystemExit("   no gzip_types directive")
types = [line.strip() for line in match.group(1).splitlines() if line.strip()]
added = [m for m in ("application/wasm", "text/javascript") if m not in types]
types.extend(added)
block = "gzip_types\n" + "".join(f"\t\t{t}\n" for t in types) + "\t\t"
text = text[: match.start()] + block + ";" + text[match.end():]
# A previous run may have left per-line ';' entries outside the block.
bad = {"text/javascript;", "application/wasm;"}
text = "".join(line for line in text.splitlines(keepends=True) if line.strip() not in bad)
path.write_text(text)
print("   gzip_types added:", ", ".join(added) if added else "already present")
PY
  docker exec -u 0 "$c" sh -lc 'nginx -t 2>&1 | tail -1; nginx -s reload 2>&1 | tail -1'
done

echo "== verify =="
curl -sSI --compressed --max-time 90 \
  https://office.hackabi.com/assets/suite/unified/opendoc/pkg/casual_doc_wasm_bg.wasm \
  | tr -d '\r' | grep -iE '^(HTTP|content-length|content-encoding|content-type)'
