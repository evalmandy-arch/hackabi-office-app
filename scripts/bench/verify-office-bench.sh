#!/bin/bash
# Verification harness for the office bench split (issue: office.hackabi.com
# must be completely independent of the desk bench).
# Run BEFORE cutover and AFTER cutover; both modes exit non-zero on any failure.
set -euo pipefail

BACKEND=${BACKEND:-office-backend-1}
FRONTEND=${FRONTEND:-office-frontend-1}
HOST=${HOST:-office.hackabi.com}
BACKEND_PORT=${BACKEND_PORT:-8000}
FRONTEND_PORT=${FRONTEND_PORT:-8080}
COOKIE_FILE=${COOKIE_FILE:-/tmp/full-cookie.txt}
PROXY_HTTPS_HOSTS=${PROXY_HTTPS_HOSTS:-office.hackabi.com desk.hackabi.com}

echo "== 1. office containers are up and healthy-looking =="
out=$(docker ps --filter "name=$BACKEND" --format "{{.Status}}"); echo "   $BACKEND: $out"; [[ "$out" == Up* ]] || { echo "backend not up"; exit 1; }
out=$(docker ps --filter "name=$FRONTEND" --format "{{.Status}}"); echo "   $FRONTEND: $out"; [[ "$out" == Up* ]] || { echo "frontend not up"; exit 1; }

echo "== 2. bench lists the office site and apps =="
docker exec "$BACKEND" bench --site "$HOST" list-apps

echo "== 3. office files round-trip from the office bench =="
docker exec "$BACKEND" sh -lc "ls -la /home/frappe/frappe-bench/apps/suite/suite/public/unified/opendoc/current.json"
echo "   engine tree present: $(docker exec $BACKEND sh -lc 'ls /home/frappe/frappe-bench/apps/suite/suite/public/unified/opendoc' | tr '\n' ' ')"

echo "== 4. HTTP checks through the office frontend (pre-cutover target: direct) =="
check() { # $1 path, $2 expected code
  code=$(curl -s -o /dev/null -w '%{http_code}' -H "Host: $HOST" "http://172.18.0.24:$FRONTEND_PORT$1")
  printf '   %-72s %s (want %s)\n' "$1" "$code" "$2"
  [ "$code" = "$2" ] || exit 1
}
check / 200
check /assets/suite/frontend/index.html 200
check /assets/suite/unified/opendoc/current.json 200
check /assets/suite/unified/opendoc/3caf98251ff3/editor.html 200
check /assets/suite/unified/opendoc/3caf98251ff3/src/document_facts.mjs 200

echo "== 5. API check =="
COOKIE=$(cat "$COOKIE_FILE")
resp=$(curl -s -H "Host: $HOST" -H "Cookie: $COOKIE" "http://172.18.0.24:$FRONTEND_PORT/api/method/suite.drive.api.unified.document_info?file=99ee443a7d")
echo "   document_info: ${resp:0:120}"
echo "$resp" | grep -q '"file_name"' || { echo "API did not return document_info"; exit 1; }

echo "== 6. HTTPS reachability through Traefik (for cutover verification) =="
for H in $PROXY_HTTPS_HOSTS; do
  code=$(curl -s -o /dev/null -w '%{http_code}' --resolve "$H:443:127.0.0.1" "https://$H/")
  printf '   %-24s %s\n' "$H" "$code"
  [ "$code" = "200" ] || exit 1
done

echo "ALL OFFICE BENCH CHECKS PASS"
