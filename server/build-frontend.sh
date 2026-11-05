#!/usr/bin/env bash
#
# Build the Home Office single-page app.
#
# Output lands inside the Python package so the result is exactly what the
# bench serves:
#
#   suite/public/frontend/     hashed JS/CSS, PWA icons, splash screens
#   suite/www/suite.html       the page shell rendered at /suite, /drive, ...
#   suite/www/service-worker.js
#
# Usage (from the repository root or from server/):
#   ./server/build-frontend.sh
#
# Requires Node 20.19+ (Node 22 recommended).
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d node_modules ]; then
  echo "==> installing frontend dependencies (first run takes a few minutes)"
  yarn install --frozen-lockfile
fi

echo "==> building"
yarn build

echo
echo "==> done"
echo "    assets : $(pwd)/suite/public/frontend"
echo "    shell  : $(pwd)/suite/www/suite.html"
echo "    service worker: $(pwd)/suite/www/service-worker.js"
