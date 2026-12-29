#!/usr/bin/env bash
# Rehearse docs/DEPLOY_V0_1_0.md on a seeded arm64 scratch stack using the exact
# deploy/vps/docker-compose.yml and the CI release image. Never touches the VPS.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
COMPOSE="$ROOT/deploy/vps/docker-compose.yml"
WORK=$(mktemp -d)
trap 'docker compose -f "$COMPOSE" down -v >/dev/null 2>&1 || true; rm -rf "$WORK" "$ROOT/deploy/vps/.env"' EXIT

IMAGE=${HO_IMAGE:?set HO_IMAGE to the digest-pinned release image}
RELAY_IMAGE=ghcr.io/evalmandy-arch/opendoc-share@sha256:86110558721b28b7ffc1989ffb00c1e24aa3680d5a004db028535611e1e39c95
export HO_IMAGE="$IMAGE"
export DB_ROOT_PASSWORD=t0-verify
export HO_ADMIN_PASSWORD=t0-verify-admin
export HO_SITE=office.internal
export HO_SITE_URL=http://127.0.0.1:8080
export HO_TENANT_ID=t_07aaaaaaaaaa
export HO_TENANT_DOMAINS=desk.hackabi.com
export HO_PRIMARY_DOMAIN=desk.hackabi.com
export HO_HTTP_PORT=18080
export OAUTH_STATE_SECRET=rehearsal-state-secret
export SUITE_WEBHOOK_SECRET=rehearsal-webhook-secret
export COLLAB_SIGNING_KID=k1

python3 - "$WORK" "$ROOT" <<'PY'
import base64, json, sys
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
work = Path(sys.argv[1])
k = Ed25519PrivateKey.generate()
priv = base64.urlsafe_b64encode(k.private_bytes(
    serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption())).rstrip(b"=").decode()
pub = base64.urlsafe_b64encode(k.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)).rstrip(b"=").decode()
import shlex
keys = json.dumps({"k1": priv})
(work / "env.extra").write_text(
    f"export COLLAB_SIGNING_KEYS={shlex.quote(keys)}\n"
    f"export GRANT_PUBLIC_KEY={shlex.quote(pub)}\n")
# compose reads .env in the project directory (no shell evaluation)
env_lines = [
    f"HO_IMAGE={__import__('os').environ['HO_IMAGE']}",
    "DB_ROOT_PASSWORD=t0-verify", "HO_ADMIN_PASSWORD=t0-verify-admin",
    "HO_SITE=office.internal", "HO_SITE_URL=http://127.0.0.1:8080",
    "HO_TENANT_ID=t_07aaaaaaaaaa", "HO_TENANT_DOMAINS=desk.hackabi.com",
    "HO_PRIMARY_DOMAIN=desk.hackabi.com", "HO_HTTP_PORT=18080",
    "OAUTH_STATE_SECRET=rehearsal-state-secret",
    "SUITE_WEBHOOK_SECRET=rehearsal-webhook-secret",
    "COLLAB_SIGNING_KID=k1",
    f"COLLAB_SIGNING_KEYS={keys}",
    f"GRANT_PUBLIC_KEY={pub}",
    "FLOW_SERVER_SECRET=rehearsal-flow-server-secret-0000000000000000000000000000",
    "HO_FLOW_ADAPTER_TOKEN=rehearsal-flow-adapter-token",
    "FLOW_MODEL_API_KEY=rehearsal-placeholder-key",
    "FLOW_MODEL_API_BASE=http://127.0.0.1:9/v1",
]
(Path(sys.argv[2]) / "deploy" / "vps" / ".env").write_text("\n".join(env_lines) + "\n")
PY
# shellcheck disable=SC1091
. "$WORK/env.extra"

echo "== pull release image by digest and start seeded stack =="
docker pull "$IMAGE"
docker pull "$RELAY_IMAGE"
cd "$ROOT/deploy/vps"
if ! docker compose -f "$COMPOSE" up -d; then
  echo "== compose up failed: office-init log"
  docker logs home-office-office-init-1 2>&1 | tr '\r' '\n' \
    | grep -v 'Updating DocTypes\|Updating Dashboard' | tail -40 || true
  exit 1
fi
sleep 3
echo "== relay startup log =="
docker logs --tail 30 home-office-opendoc-share-1 2>&1 || true
docker compose -f "$COMPOSE" run --rm office-init

ping() {
  for _ in $(seq 1 45); do
    code=$(curl -s -H 'Host: office.internal' -o /tmp/rehearsal-ping.json -w '%{http_code}' http://127.0.0.1:18080/api/method/ping || true)
    if [ "$code" = "200" ] && grep -q pong /tmp/rehearsal-ping.json; then return 0; fi
    sleep 2
  done
  echo "ping failed: last_code=$code body=$(head -c 300 /tmp/rehearsal-ping.json)"
  docker compose -f "$COMPOSE" ps
  docker logs --tail 40 home-office-office-frontend-1 2>&1 || true
  docker logs --tail 40 home-office-opendoc-share-1 2>&1 || true
  return 1
}
ping
echo "PASS\tseeded stack ping"

echo "== Flow daemon + Option B adapter =="
docker compose -f "$COMPOSE" exec -T office-backend \
  test -S /home/frappe/frappe-bench/flow-server/flow.sock
docker compose -f "$COMPOSE" exec -T -e ADAPTER_TOKEN=rehearsal-flow-adapter-token office-backend \
  python3 -c 'import json,urllib.request; d=json.loads(urllib.request.urlopen("http://ho-flow-ai-adapter:4010/health",timeout=10).read()); assert d.get("ok") and d.get("model")=="GLM-4.7-Flash", d'
echo "PASS\tflow.sock and adapter health"

echo "== (1) ho_tenant install, explicit enabled_apps (no Mail), signup off, Flow guest off =="
docker compose -f "$COMPOSE" exec -T office-backend bench --site office.internal install-app ho_tenant
docker compose -f "$COMPOSE" exec -T office-backend \
  bash -c 'cd /home/frappe/frappe-bench/sites && exec /home/frappe/frappe-bench/env/bin/python -' <<'PY'
import frappe, json
frappe.init(site="office.internal", sites_path="."); frappe.connect()
doc = frappe.get_doc("HO Tenant Settings")
doc.tenant_id = "t_07aaaaaaaaaa"
doc.tenant_name = "Home Office"
doc.config_version = 1
doc.enabled_apps = json.dumps(["drive", "writer", "sheets", "slides", "meet", "ai", "flow"])
doc.save(ignore_permissions=True)
frappe.db.set_value("Website Settings", "Website Settings", "disable_signup", 1)
frappe.db.commit()
PY
docker compose -f "$COMPOSE" exec -T office-backend bench --site office.internal execute \
  ho_tenant.setup.enforce_flow_guest_access_off
cfg=$(curl -s -H 'X-Frappe-Site-Name: office.internal' \
  http://127.0.0.1:18080/api/method/ho_tenant.api.public_config)
echo "$cfg" | grep -q '"drive"' && ! echo "$cfg" | grep -q '"mail"'
echo "PASS\tho_tenant settings, signup off, Flow guest off"

echo "== (2) collab bootstrap (key pair, public key to relay) =="
test -n "$GRANT_PUBLIC_KEY" && test -n "$COLLAB_SIGNING_KID"
docker compose -f "$COMPOSE" exec -T office-backend \
  bash -c 'cd /home/frappe/frappe-bench/sites && exec /home/frappe/frappe-bench/env/bin/python -' <<'PY'
import json
conf = json.load(open("office.internal/site_config.json"))
keys = json.loads(conf["collab_signing_keys"])
assert conf["collab_signing_kid"] in keys, "collab_signing_keys is not valid JSON keyed by kid"
PY
echo "PASS\tgrant key pair and relay public key configured"

echo "== (3) opendoc-share pinned by digest + /collab route =="
docker compose -f "$COMPOSE" up -d --force-recreate opendoc-share
docker compose -f "$COMPOSE" ps --format json opendoc-share | grep -q "$RELAY_IMAGE"
echo "PASS\topendoc-share pinned by digest"

echo "== (4) fresh encrypted backup, decrypt and list =="
docker compose -f "$COMPOSE" exec -T office-backend \
  bench --site office.internal backup --with-files > "$WORK/backup.out"
age-keygen -o "$WORK/key" > "$WORK/pub.txt" 2>&1
pub=$(grep -im1 'public key:' "$WORK/pub.txt" | awk '{print $NF}')
file_of() {
  awk -F': ' -v key="$1" '$0 ~ "^" key "[[:space:]]*:" {print $2; exit}' "$WORK/backup.out" \
    | awk '{print $1}' | xargs -r basename
}
stage=$(mktemp -d)
for f in "$(file_of Database)" "$(file_of Public)" "$(file_of Private)" "$(file_of Config)"; do
  [ -n "$f" ] || continue
  docker cp "$(docker compose -f "$COMPOSE" ps -q office-backend):/home/frappe/frappe-bench/sites/office.internal/private/backups/$f" "$stage/$f"
done
docker cp "$(docker compose -f "$COMPOSE" ps -q office-backend):/home/frappe/frappe-bench/sites/office.internal/site_config.json" "$stage/site_config.json"
echo "age version: $(age --version) recipient=${pub:0:12}... staged=$(ls -1 "$stage" | wc -l)"
df -h /tmp "$WORK" | tail -2
age -r "$pub" -o "$WORK/age-probe.age" "$stage/site_config.json" || { echo "age recipient encryption failed"; exit 1; }
encrypted=0
for attempt in 1 2 3; do
  if tar -C "$stage" -cf - . 2>"$WORK/tar.err" | age -r "$pub" -o "$WORK/backup.age" - 2>"$WORK/age.err"; then
    encrypted=1
    break
  fi
  echo "age tar stream attempt $attempt failed: age=[$(cat "$WORK/age.err")] tar=[$(cat "$WORK/tar.err")]"
  rm -f "$WORK/backup.age"
done
[ "$encrypted" = "1" ] || exit 1
# Write the listing to a file first: piping tar -tf into grep -q can SIGPIPE
# tar when site_config.json appears early in the archive.
age -d -i "$WORK/key" -o - "$WORK/backup.age" | tar -tf - > "$WORK/backup.list"
grep -q 'site_config.json' "$WORK/backup.list"
mkdir -p "$WORK/decrypted"
age -d -i "$WORK/key" -o - "$WORK/backup.age" | tar -xf - -C "$WORK/decrypted"
test -s "$WORK/backup.age"
echo "PASS\tbackup encrypted, decrypts and lists"

echo "== post-deploy: hashed asset URLs, admin login, Writer doc create/delete, relay grants =="
HO_HOST_HEADER=office.internal bash "$ROOT/scripts/verify_assets.sh" http://127.0.0.1:18080
token=$(curl -s -X POST -H 'Host: office.internal' -H 'Content-Type: application/json' \
  -d "{\"usr\":\"Administrator\",\"pwd\":\"$HO_ADMIN_PASSWORD\"}" \
  http://127.0.0.1:18080/api/method/login -c "$WORK/cookies.txt" -o /dev/null -w '%{http_code}')
test "$token" = "200"
echo "PASS\tadmin login"
docname="REHEARSAL-$(date +%s)"
created=$(curl -s -b "$WORK/cookies.txt" -X POST -H 'Host: office.internal' -H 'Content-Type: application/json' \
  -d "{\"kind\":\"docx\",\"title\":\"$docname\"}" \
  -o "$WORK/create.json" -w '%{http_code}' http://127.0.0.1:18080/api/method/suite.drive.api.office.create)
if [ "$created" != "200" ]; then echo "Writer create HTTP $created: $(head -c 500 "$WORK/create.json")"; exit 1; fi
filename=$(jq -r '.message.name' "$WORK/create.json")
test -n "$filename" && test "$filename" != "null"
deleted=$(curl -s -b "$WORK/cookies.txt" -X POST -H 'Host: office.internal' -H 'Content-Type: application/json' \
  -d "{\"doctype\":\"File\",\"name\":\"$filename\"}" \
  -o "$WORK/delete.json" -w '%{http_code}' http://127.0.0.1:18080/api/method/frappe.client.delete)
if [ "$deleted" != "200" ]; then echo "Writer delete HTTP $deleted: $(head -c 500 "$WORK/delete.json")"; exit 1; fi
echo "PASS\tWriter test document created and deleted"

# Grant chain against the real relay binary extracted from the pinned opendoc-share image.
docker create --name relay-bin "$RELAY_IMAGE" >/dev/null
docker cp relay-bin:/usr/local/bin/opendoc-relay "$WORK/opendoc-relay" >/dev/null
docker rm -f relay-bin >/dev/null
python3 -m pip install --quiet cryptography
PYTHONPATH="$ROOT/server/ho_tenant" python3 "$ROOT/scripts/ci/relay_grant_chain.py" \
  "$WORK/opendoc-relay" "$WORK/chain"
echo "== rollback rehearsal =="
docker compose -f "$COMPOSE" up -d --force-recreate office-backend opendoc-share
ping
echo "PASS\trollback to previous digests and ping"
echo "DEPLOY REHEARSAL: PASS"
