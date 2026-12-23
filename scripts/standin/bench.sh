#!/bin/bash
# TEST-ONLY stand-in for the Frappe `bench` CLI. It exists solely so the T0.1
# Dockerfile pipeline can be built and exercised where the private base image
# is unavailable. It does not run Frappe and must never be shipped.
set -euo pipefail
ROOT=/home/frappe/frappe-bench
cmd="${1:-}"
case "$cmd" in
  version)
    echo "erpnext 16.52.1  ()"
    echo "frappe 16.64.0  ()"
    echo "gameplan 0.1.24 HEAD (a3ea329)"
    echo "raven 3.2.0 HEAD (5a5e4c4)"
    echo "suite 0.0.1  ()"
    echo "telephony 0.0.1 develop (9447577)"
    ;;
  get-app)
    url="${2:?missing app url}"
    name=$(basename "$url" .git)
    target="$ROOT/apps/$name"
    [ -d "$target" ] || git clone --quiet "$url" "$target"
    case "$name" in
      raven)
        git -C "$target" checkout --quiet 5a5e4c48e477831d82943ba241e20cc9fb6ce578
        # The real `bench build` emits this page; the stand-in has no asset
        # build, so create the artifact check.py asserts on.
        mkdir -p "$target/raven/www"
        printf '<html><head></head><body>stand-in Raven</body></html>\n' > "$target/raven/www/raven.html"
        ;;
      gameplan) git -C "$target" checkout --quiet a3ea329b8e41d71ab62b698aa8f892e4f09fcb5d ;;
    esac
    # The real `bench get-app` creates an editable install; mirror that so
    # check.py's `import raven` works in the stand-in image.
    sp=$(python -c 'import site; print(site.getsitepackages()[0])')
    echo "$target" > "$sp/$name.pth"
    echo "stand-in get-app $name"
    ;;
  build)
    echo "stand-in build ${3:-}"
    ;;
  new-site)
    site="${2:?missing site name}"
    mkdir -p "$ROOT/sites/$site"
    printf '{"db_name":"standin_%s","host_name":"http://%s"}\n' "$site" "$site" > "$ROOT/sites/$site/site_config.json"
    echo "stand-in created site $site (no database)"
    ;;
  --site)
    site="${2:?missing site}"
    action="${3:-}"
    case "$action" in
      list-apps) printf 'frappe   16.64.0 UNVERSIONED\nsuite    0.0.1   UNVERSIONED\nraven    3.2.0   HEAD\n' ;;
      *) echo "stand-in site action: $action" ;;
    esac
    ;;
  start)
    echo "stand-in bench start (http server on 8000)"
    cd "$ROOT"
    python3 -m http.server 8000
    ;;
  *)
    echo "stand-in bench: $*"
    ;;
esac
