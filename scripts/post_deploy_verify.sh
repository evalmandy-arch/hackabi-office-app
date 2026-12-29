#!/usr/bin/env bash
# Post-deploy verification + automatic rollback for v0.1.0 on the live stack.
# Never prints secrets. Run from /opt/home-office on the VPS after deploy.sh.
set -uo pipefail
BASE=http://127.0.0.1:8080
PREVIOUS=ghcr.io/evalmandy-arch/hackabi-office-backend@sha256:f26f6072d12ee1faa9f0e1ecff1ad6f785d0518ab6207667339e10aa1f3d72f8
FAILED=0

rollback() {
  echo "POST-DEPLOY CHECK FAILED: $1"
  echo "== automatic rollback to $PREVIOUS"
  sed -i "s#^HO_IMAGE=.*#HO_IMAGE=$PREVIOUS#" /opt/home-office/.env
  docker compose --project-directory /opt/home-office -f /opt/home-office/docker-compose.yml \
    stop office-flow flow-ai-adapter || true
  docker compose --project-directory /opt/home-office -f /opt/home-office/docker-compose.yml \
    up -d --force-recreate office-backend office-queue-long office-queue-short \
    office-scheduler office-websocket office-frontend opendoc-share
  sleep 15
  curl -s -o /dev/null -w 'ping after rollback: %{http_code}\n' "$BASE/api/method/ping" || true
  echo "ROLLBACK EXECUTED"
  exit 1
}

echo "== hashed asset URLs"
bash /opt/home-office/scripts/verify_assets.sh https://desk.hackabi.com || FAILED=1
[ "$FAILED" -eq 0 ] || rollback "asset check"

echo "== Frappe desk/login bundle URLs"
login_fail=0
for u in $(curl -s https://desk.hackabi.com/login | grep -oE '/assets/frappe/dist/(css|js)/[^"'"'"' ]+\.(css|js)' | sort -u); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "https://desk.hackabi.com$u" || true)
  [ "$code" = "200" ] || { echo "BAD ASSET $code $u"; login_fail=$((login_fail + 1)); }
done
[ "$login_fail" -eq 0 ] || rollback "Frappe desk/login asset check ($login_fail failures)"

echo "== admin login (password from 600 file, never printed)"
code=$(curl -s -o /tmp/post-login.json -w '%{http_code}' -c /tmp/post-cookies.txt \
  -X POST -H 'Content-Type: application/json' \
  -d "{\"usr\":\"Administrator\",\"pwd\":\"$(cat /opt/home-office/admin-password.txt)\"}" \
  "$BASE/api/method/login" || true)
[ "$code" = "200" ] || rollback "admin login HTTP $code"
echo "PASS admin login"

echo "== create and delete a test Writer document"
doc="V010-VERIFY-$(date +%s)"
created=$(curl -s -b /tmp/post-cookies.txt -o /tmp/post-create.json -w '%{http_code}' \
  -X POST -H 'Content-Type: application/json' \
  -d "{\"kind\":\"docx\",\"title\":\"$doc\"}" \
  "$BASE/api/method/suite.drive.api.office.create" || true)
[ "$created" = "200" ] || rollback "Writer doc create HTTP $created: $(head -c 300 /tmp/post-create.json)"
filename=$(jq -r '.message.name' /tmp/post-create.json)
[ -n "$filename" ] && [ "$filename" != "null" ] || rollback "Writer doc create returned no File name"
echo "PASS Writer document created"

echo "== two editor clients through the relay with real grants"
# Extract the relay binary from the deployed opendoc-share image and mint real
# grants via the live site's ho_tenant.collab.issue_grant for the test File.
cid=$(docker create "$(grep '^HO_RELAY_IMAGE=' /opt/home-office/.env | cut -d= -f2-)") || rollback "relay image missing"
docker cp "$cid:/usr/local/bin/opendoc-relay" /tmp/opendoc-relay-live >/dev/null || rollback "relay binary missing"
docker rm -f "$cid" >/dev/null
rm -rf /tmp/live-relay-check
bash /opt/home-office/scripts/live_relay_chain.sh /tmp/opendoc-relay-live "$filename" || rollback "live relay grant chain"
echo "PASS live relay two-client grant chain"

deleted=$(curl -s -b /tmp/post-cookies.txt -o /tmp/post-delete.json -w '%{http_code}' \
  -X POST -H 'Content-Type: application/json' \
  -d "{\"doctype\":\"File\",\"name\":\"$filename\"}" \
  "$BASE/api/method/frappe.client.delete" || true)
[ "$deleted" = "200" ] || rollback "Writer doc delete HTTP $deleted: $(head -c 300 /tmp/post-delete.json)"
echo "PASS Writer document deleted"

rm -f /tmp/post-login.json /tmp/post-cookies.txt /tmp/post-create.json /tmp/post-delete.json /tmp/opendoc-relay-live
echo "POST-DEPLOY VERIFICATION: PASS"
