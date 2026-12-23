#!/usr/bin/env bash
# T0.3 tenant gate, run identically in CI (container.yml tenant-verify) and
# locally (`make local-verify`).
#
# Environment:
#   VERIFY_SERVICES=external|compose  CI provides MariaDB/Redis; compose starts them
#   BENCH_DIR      where the throwaway bench lives (default: <repo>/frappe-bench)
#   PYTHON         interpreter for the bench (must be 3.14)
#   DOCKER         docker CLI (docker, or docker.exe under WSL with Docker Desktop)
#   SITE, TENANT_ID, AGENT_SECRET, FRAPPE_SHA
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$ROOT" || exit 1
# shellcheck source=lib.sh
. "$HERE/lib.sh"

SITE=${SITE:-t0test.internal}
TENANT_ID=${TENANT_ID:-t_test12345678}
AGENT_SECRET=${AGENT_SECRET:-t0-verify-secret}
FRAPPE_SHA=${FRAPPE_SHA:-d55593311f2767abf58c3ed588f69f0a24b249d8}
BENCH_DIR=${BENCH_DIR:-$ROOT/frappe-bench}
PYTHON=${PYTHON:-python}
VERIFY_SERVICES=${VERIFY_SERVICES:-external}
# tenant = T0.3 checks; relay-grant = the T0.4 grant endpoint check
GATE=${GATE:-tenant}
RECREATE_BENCH=${RECREATE_BENCH:-0}
RECREATE_SITE=${RECREATE_SITE:-0}
DB_HOST=${DB_HOST:-127.0.0.1}  # ho-host-allow: local scratch services
DB_PORT=${DB_PORT:-3306}
DB_ROOT_USERNAME=${DB_ROOT_USERNAME:-root}
DB_ROOT_PASSWORD=${DB_ROOT_PASSWORD:-t0-verify}
REDIS_URL=${REDIS_URL:-redis://127.0.0.1:6379}  # ho-host-allow: local scratch services
BASE=http://127.0.0.1:8000  # ho-host-allow: local scratch services

print_commit "$ROOT"

services() {
  local docker=${DOCKER:-docker}
  local compose_file=$ROOT/scripts/ci/verify-compose.yml
  # Under WSL the Docker CLI may be the Windows executable (Docker Desktop):
  # it needs a Windows path. In CI this branch never runs.
  if command -v wslpath >/dev/null 2>&1 && [ "${docker##*/}" = docker.exe ]; then
    compose_file=$(wslpath -w "$compose_file" | tr '\\' '/')
  fi
  echo "docker=$docker compose_file=$compose_file"
  "$docker" compose -f "$compose_file" up -d --wait
}

module_list() {
  test "$(cat server/ho_tenant/ho_tenant/modules.txt)" = home_office_tenant
}

install_frappe() {
  require git || return 1
  require "$PYTHON" || return 1
  if [ -d "$BENCH_DIR/env" ]; then
    echo "bench already installed: skipping the Frappe fetch"
    bench=$(dirname "$(command -v "$PYTHON")")/bench
    [ -x "$bench" ] || bench=$(command -v bench)
    [ -n "$bench" ] || return 1
    echo "$bench" > "$BENCH_DIR/.bench-bin"
    return 0
  fi
  if [ ! -d /tmp/frappe/.git ]; then
    # Fetch only the pinned commit: a full clone of frappe is large and the
    # connection drops mid-clone on slow links.
    local attempt
    for attempt in 1 2 3; do
      rm -rf /tmp/frappe
      mkdir -p /tmp/frappe
      if git -C /tmp/frappe init --quiet &&
        git -C /tmp/frappe remote add origin https://github.com/frappe/frappe &&
        git -C /tmp/frappe -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 \
          fetch --quiet --depth 1 origin "$FRAPPE_SHA" &&
        git -C /tmp/frappe checkout --quiet FETCH_HEAD; then
        break
      fi
      echo "frappe fetch failed (attempt $attempt), retrying"
      sleep 10
    done
  fi
  test "$(git -C /tmp/frappe rev-parse HEAD)" = "$FRAPPE_SHA" || return 1
  "$PYTHON" -m pip install --upgrade pip || return 1
  "$PYTHON" -m pip install frappe-bench || return 1
  if [ "$RECREATE_BENCH" = 1 ] && [ -d "$BENCH_DIR" ]; then rm -rf "$BENCH_DIR"; fi
  if [ ! -d "$BENCH_DIR" ]; then
    bench init --skip-assets --skip-redis-config-generation \
      --frappe-path /tmp/frappe --python "$PYTHON" "$BENCH_DIR" || return 1
  fi
  # bench must be the one from this interpreter (local venv vs CI PATH).
  local bench
  bench="$(dirname "$(command -v "$PYTHON")")/bench"
  [ -x "$bench" ] || bench=$(command -v bench)
  [ -n "$bench" ] || return 1
  echo "$bench" > "$BENCH_DIR/.bench-bin"
}

bench_bin() {
  if [ -f "$BENCH_DIR/.bench-bin" ]; then cat "$BENCH_DIR/.bench-bin"; else command -v bench; fi
}

configure_bench() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    "$bench" set-config -g db_host "$DB_HOST" &&
      "$bench" set-config -gp db_port "$DB_PORT" &&
      "$bench" set-config -g redis_cache "$REDIS_URL" &&
      "$bench" set-config -g redis_queue "$REDIS_URL" &&
      "$bench" set-config -g redis_socketio "$REDIS_URL" &&
      "$bench" set-config -gp socketio_port 9000
  )
}

new_site() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    if [ -d "sites/$SITE" ] && [ "$RECREATE_SITE" = 1 ]; then
      # The site's database user may belong to another server; a scratch site
      # is disposable, so drop and recreate it.
      "$bench" drop-site "$SITE" --force --no-backup \
        --db-root-username "$DB_ROOT_USERNAME" --db-root-password "$DB_ROOT_PASSWORD" || exit 1
    fi
    # Idempotent locally: an existing scratch site is reused.
    if [ -d "sites/$SITE" ]; then echo "site $SITE already exists"; exit 0; fi
    "$bench" new-site "$SITE" --db-root-username "$DB_ROOT_USERNAME" \
      --db-root-password "$DB_ROOT_PASSWORD" \
      --admin-password t0-verify --no-mariadb-socket
  )
}

install_ho_tenant() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    rm -rf apps/ho_tenant
    cp -r "$ROOT/server/ho_tenant" apps/ho_tenant || exit 1
    grep -qx ho_tenant sites/apps.txt || printf '\nho_tenant\n' >> sites/apps.txt
    sp=$(env/bin/python -c 'import site; print(site.getsitepackages()[0])') || exit 1
    echo "$PWD/apps/ho_tenant" > "$sp/ho_tenant.pth"
    "$bench" --site "$SITE" install-app ho_tenant &&
      "$bench" --site "$SITE" set-config ho_tenant_agent_secret "$AGENT_SECRET" &&
      env/bin/python -c 'import ho_tenant.api, ho_tenant.config, ho_tenant.calendar, ho_tenant.oauth'
  )
}

initialise_settings() {
  (
    cd "$BENCH_DIR" || exit 1
    env/bin/python - "$SITE" "$TENANT_ID" <<'PY'
import sys

import frappe

site, tenant_id = sys.argv[1], sys.argv[2]
frappe.init(site=site, sites_path="sites")
frappe.connect()
doc = frappe.get_doc("HO Tenant Settings")
doc.tenant_id = tenant_id
doc.tenant_name = "Tenant Verify"
doc.config_version = 1
doc.save(ignore_permissions=True)
frappe.db.commit()
print("tenant settings initialised")
PY
  )
}

serve_site() {
  (
    cd "$BENCH_DIR" || exit 1
    pkill -f "serve --port 8000" >/dev/null 2>&1 || true
    nohup "$(bench_bin)" serve --port 8000 --noreload > /tmp/serve.log 2>&1 &
    attempt=0
    while [ $attempt -lt 30 ]; do
      if curl -sf --max-time 5 -H "X-Frappe-Site-Name: $SITE" "$BASE/api/method/ping" >/dev/null; then exit 0; fi
      attempt=$((attempt + 1))
      sleep 2
    done
    cat /tmp/serve.log || true
    exit 1
  )
}

http_checks() {
  HO_BASE=$BASE HO_SITE=$SITE HO_TENANT_ID=$TENANT_ID HO_SECRET=$AGENT_SECRET \
    python3 scripts/ci/tenant_http_tests.py
}

missing_secret() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    "$bench" --site "$SITE" set-config ho_tenant_agent_secret "" &&
      "$bench" --site "$SITE" clear-cache || exit 1
    code=$(curl -s -o /dev/null -w '%{http_code}' -H "X-Frappe-Site-Name: $SITE" \
      -H 'Content-Type: application/json' -H 'X-HO-Signature: whatever' \
      -d "{\"tenant_id\":\"$TENANT_ID\",\"timestamp\":1,\"config_version\":9}" \
      "$BASE/api/method/ho_tenant.api.apply_config")
    echo "missing-secret HTTP $code"
    "$bench" --site "$SITE" set-config ho_tenant_agent_secret "$AGENT_SECRET"
    "$bench" --site "$SITE" clear-cache
    test "$code" -ge 400
  )
}

build_spa() {
  # Local reruns may reuse an already built SPA (CI always builds).
  if [ "${SKIP_SPA_BUILD:-0}" = 1 ] && [ -f "$ROOT/server/suite/public/frontend/index.html" ]; then
    echo "SKIP_SPA_BUILD=1: reusing the existing SPA build"
    return 0
  fi
  (
    cd server || exit 1
    yarn config set network-timeout 600000 -g >/dev/null 2>&1 || true
    attempt=1
    while [ $attempt -le 3 ]; do
      if yarn install --frozen-lockfile; then break; fi
      echo "yarn install failed (attempt $attempt), retrying"
      attempt=$((attempt + 1))
      sleep 15
    done
    attempt=1
    while [ $attempt -le 2 ]; do
      if yarn build; then exit 0; fi
      echo "yarn build failed (attempt $attempt), retrying"
      attempt=$((attempt + 1))
      sleep 5
    done
    exit 1
  )
}

branding() {
  getent hosts a.localtest.me >/dev/null 2>&1 || {
    echo "a.localtest.me does not resolve; add '127.0.0.1 a.localtest.me' to /etc/hosts" >&2  # ho-host-allow: local scratch services
    return 1
  }
  # Playwright is installed in a temp dir: installing it into the frontend
  # would re-resolve the app's git dependencies (slow and flaky).
  local tools
  tools=$(mktemp -d) || return 1
  (
    cd "$tools" || exit 1
    npm init -y >/dev/null &&
      npm install --no-audit --no-fund @playwright/test &&
      npx playwright install chromium || exit 1
    # One copy only: the spec and the CLI must resolve the same install, or
    # Playwright reports "test() called here" from a second instance.
    for package in @playwright playwright playwright-core; do
      if [ -d "$tools/node_modules/$package" ]; then
        rm -rf "$ROOT/server/frontend/node_modules/$package"
        cp -r "$tools/node_modules/$package" "$ROOT/server/frontend/node_modules/$package"
      fi
    done
    cd "$ROOT/server/frontend" || exit 1
    HO_API_BASE=$BASE HO_SITE=$SITE HO_TENANT_ID=$TENANT_ID HO_SECRET=$AGENT_SECRET \
      node ./node_modules/@playwright/test/cli.js test --config playwright.tenant.config.ts
  )
}


# The grant endpoint of the relay service, against this site: a user without
# access to the document must be refused (403), never handed a grant.
relay_grant_403() {
  (
    cd "$BENCH_DIR" || exit 1
    env/bin/python - "$SITE" <<'PY'
import sys

import frappe

site = sys.argv[1]
frappe.init(site=site, sites_path="sites")
frappe.connect()
email = "cal-no-access@example.com"
if not frappe.db.exists("User", email):
    frappe.get_doc({
        "doctype": "User", "email": email, "first_name": "no-access",
        "send_welcome_email": 0, "new_password": "cal-pass-123456",
    }).insert(ignore_permissions=True)
frappe.db.commit()
PY
    public_base=http://127.0.0.1:8100  # ho-host-allow: local scratch relay
    nohup env PORT=8100 ROOMS_DIR=/tmp/relay-rooms TENANT_ID="$TENANT_ID" \
      SITE_URL="$BASE" SITE_NAME="$SITE" FRAPPE_BASE="$BASE" \
      PUBLIC_BASE="$public_base" RELAY_BIN=/bin/true \
      node "$ROOT/server/unified_office/share/app.mjs" > /tmp/relay.log 2>&1 &
    for attempt in $(seq 1 30); do
      if curl -sf --max-time 3 http://127.0.0.1:8100/healthz >/dev/null; then break; fi  # ho-host-allow: local scratch relay
      sleep 1
    done
    curl -sf --max-time 3 http://127.0.0.1:8100/healthz >/dev/null || { cat /tmp/relay.log; exit 1; }  # ho-host-allow: local scratch relay
    sid=$(curl -s -D - -o /dev/null -H "X-Frappe-Site-Name: $SITE" \
      -d 'usr=cal-no-access@example.com' --data-urlencode 'pwd=cal-pass-123456' \
      "$BASE/api/method/login" | sed -n 's/^set-cookie: sid=\([^;]*\).*/\1/ip' | head -1)
    [ -n "$sid" ] || { echo "no session cookie"; exit 1; }
    code=$(curl -s -o /tmp/grant.out -w '%{http_code}' -X POST -H "X-Frappe-Site-Name: $SITE" \
      -H "Cookie: sid=$sid" http://127.0.0.1:8100/rooms/room-1/grant)  # ho-host-allow: local scratch relay
    echo "grant HTTP $code: $(cat /tmp/grant.out)"
    pkill -f "share/app.mjs" >/dev/null 2>&1 || true
    test "$code" = "403"
  )
}


# Flow guest chat must stay off: no public agent survives a sync.
# Positive control first (a public agent must exist), then a real migrate.
flow_guest_off() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    SITE_ARG=$SITE

    make_public() {
      env/bin/python - "$SITE_ARG" <<'PY'
import sys

import frappe

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
if not frappe.db.exists("DocType", "Flow Agent"):
    print("no Flow Agent doctype")
    raise SystemExit(2)
agents = frappe.get_all("Flow Agent", pluck="name", limit=1)
if agents:
    frappe.db.set_value("Flow Agent", agents[0], "public", 1)
    name = agents[0]
else:
    doc = frappe.get_doc({"doctype": "Flow Agent", "title": "T0 verify agent", "instructions": "t0", "public": 1})
    doc.flags.ignore_links = True
    doc.flags.ignore_mandatory = True
    doc.insert(ignore_permissions=True)
    name = doc.name
frappe.db.commit()
public = frappe.get_all("Flow Agent", filters={"public": 1}, pluck="name")
print("public agents:", public)
raise SystemExit(0 if public else 1)
PY
    }

    assert_none_public() {
      env/bin/python - "$SITE_ARG" <<'PY'
import sys

import frappe

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
public = frappe.get_all("Flow Agent", filters={"public": 1}, pluck="name")
print("public agents after migrate:", public)
raise SystemExit(1 if public else 0)
PY
    }

    echo "== positive control: a public agent exists before the migrate"
    if ! make_public; then
      echo "could not create a public agent to prove the control"
      exit 1
    fi

    echo "== real bench migrate"
    "$bench" --site "$SITE_ARG" migrate > /tmp/flow-migrate-1.log 2>&1
    echo "migrate_exit=$?"
    assert_none_public || exit 1

    echo "== the sync re-creates a public agent, the next migrate closes it again"
    make_public >/dev/null || exit 1
    "$bench" --site "$SITE_ARG" migrate > /tmp/flow-migrate-2.log 2>&1
    echo "migrate2_exit=$?"
    assert_none_public
  )
}

oauth_two_site() {
  (
    cd "$BENCH_DIR" || exit 1
    bench=$(bench_bin)
    SITE_B=${SITE_B:-t0second.internal}
    BASE=http://127.0.0.1:8000  # ho-host-allow: local scratch services

    if [ ! -d "sites/$SITE_B" ]; then
      "$bench" new-site "$SITE_B" --db-root-username "$DB_ROOT_USERNAME" \
        --db-root-password "$DB_ROOT_PASSWORD" --admin-password t0-verify \
        --no-mariadb-socket || exit 1
    fi

    for s in "$SITE" "$SITE_B"; do
      "$bench" --site "$s" set-config tenant_domains "$s" || exit 1
      "$bench" --site "$s" set-config oauth_state_secret "state-secret-$s" || exit 1
      env/bin/python - "$s" > "/tmp/oauth-client-$s.json" <<'PY'
import json
import sys

import frappe

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
from ho_tenant.oauth_clients import ensure_oauth_client

name = ensure_oauth_client("/auth/oauth/callback")
# bench console has no request-level commit: without this the client is
# rolled back when the helper exits.
frappe.db.commit()
doc = frappe.get_doc("OAuth Client", name)
print(json.dumps({
    "client_id": doc.client_id,
    "client_secret": doc.get_password("client_secret"),
    "redirect_uri": doc.default_redirect_uri,
}))
PY
      test -s "/tmp/oauth-client-$s.json" || exit 1
    done

    read_field() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$1" "$2"; }
    A_ID=$(read_field "/tmp/oauth-client-$SITE.json" client_id)
    A_SECRET=$(read_field "/tmp/oauth-client-$SITE.json" client_secret)
    A_REDIRECT=$(read_field "/tmp/oauth-client-$SITE.json" redirect_uri)
    B_ID=$(read_field "/tmp/oauth-client-$SITE_B.json" client_id)
    B_SECRET=$(read_field "/tmp/oauth-client-$SITE_B.json" client_secret)
    B_REDIRECT=$(read_field "/tmp/oauth-client-$SITE_B.json" redirect_uri)
    A_REDIRECT_ENCODED=$(python3 - "/tmp/oauth-client-$SITE.json" <<'PY'
import json
import sys
import urllib.parse

print(urllib.parse.quote(json.load(open(sys.argv[1]))["redirect_uri"], safe=""))
PY
)

    # The authorize page is broken by a stock Flow after_request hook in this
    # bench (frappe/flow/launcher.py:24 does response.status_code on None), so a
    # code is created through its DocType, exactly as the OAuth server stores it.
    mint_code() { # $1 validity
      env/bin/python - "$SITE" "$A_REDIRECT" "$1" <<'PY'
import sys

import frappe
from frappe.utils import add_to_date, now_datetime

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
client = frappe.db.get_value("OAuth Client", {"app_name": "Home Office"}, "name")
code = frappe.generate_hash(length=24)
frappe.get_doc({
    "doctype": "OAuth Authorization Code",
    "client": client,
    "user": "Administrator",
    "scopes": "openid",
    "authorization_code": code,
    "expiration_time": add_to_date(now_datetime(), minutes=5),
    "redirect_uri_bound_to_authorization_code": sys.argv[2],
    "validity": sys.argv[3],
}).insert(ignore_permissions=True)
frappe.db.commit()
print(code, end="")
PY
    }

    token_status() { # $1 site header, $2 client id, $3 secret, $4 redirect, $5 code
      curl -s -o /tmp/token-response.json -w '%{http_code}' -H "Host: $1" \
        -d "grant_type=authorization_code&code=$5&client_id=$2&client_secret=$3&redirect_uri=$4" \
        "$BASE/api/method/frappe.integrations.oauth2.get_token"
    }

    # Positive control first: A's own flow completes.
    code=$(mint_code Valid)
    echo "test code: $code"
    status=$(token_status "$SITE" "$A_ID" "$A_SECRET" "$A_REDIRECT" "$code")
    echo "A code at A (positive control): HTTP $status $(head -c 120 /tmp/token-response.json)"
    test "$status" = "200"

    # A's code replayed at B: B has never seen it.
    code=$(mint_code Valid)
    status=$(token_status "$SITE_B" "$B_ID" "$B_SECRET" "$B_REDIRECT" "$code")
    echo "A code at B: HTTP $status $(head -c 160 /tmp/token-response.json)"
    test "$status" != "200"

    # A tampered code is refused at A.
    status=$(token_status "$SITE" "$A_ID" "$A_SECRET" "$A_REDIRECT" "${code}x")
    echo "tampered code at A: HTTP $status"
    test "$status" != "200"

    # An invalid/expired code is refused at A.
    code=$(mint_code Invalid)
    status=$(token_status "$SITE" "$A_ID" "$A_SECRET" "$A_REDIRECT" "$code")
    echo "invalid code at A: HTTP $status"
    test "$status" != "200"

    # A's state replayed at B is not accepted by the tenant-bound verifier.
    state_a=$(env/bin/python - "$SITE" <<'PY'
import sys

import frappe

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
from ho_tenant.oauth import oauth_state

print(oauth_state(sys.argv[1]))
PY
)
    state_b=$(env/bin/python - "$SITE_B" "$state_a" <<'PY'
import sys

import frappe

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
from ho_tenant.oauth import verify_oauth_state

print("1" if verify_oauth_state(sys.argv[2], sys.argv[1]) else "0", end="")
PY
)
    echo "A state verified on B: $state_b"
    test "$state_b" = "0"

    expired=$(env/bin/python - "$SITE" <<'PY'
import sys

import frappe

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
from ho_tenant.oauth import STATE_TTL_SECONDS, oauth_state, verify_oauth_state

state = oauth_state(sys.argv[1], now=1000)
print("1" if verify_oauth_state(state, sys.argv[1], now=1000 + STATE_TTL_SECONDS + 1) else "0", end="")
PY
)
    echo "expired state verified: $expired"
    test "$expired" = "0"

    tampered=$(env/bin/python - "$SITE" "$state_a" <<'PY'
import sys

import frappe

frappe.init(site=sys.argv[1], sites_path="sites")
frappe.connect()
from ho_tenant.oauth import verify_oauth_state

print("1" if verify_oauth_state(sys.argv[2] + "x", sys.argv[1]) else "0", end="")
PY
)
    echo "tampered state verified: $tampered"
    test "$tampered" = "0"
  )
}

if [ "$VERIFY_SERVICES" = compose ]; then step services services; fi
step module_list module_list
step install_frappe install_frappe
step configure_bench configure_bench
step new_site new_site
step install_ho_tenant install_ho_tenant
step initialise_settings initialise_settings
step serve_site serve_site

case "$GATE" in
  tenant)
    step flow_guest_off flow_guest_off
    step http_checks http_checks
    step missing_secret missing_secret
    step build_spa build_spa
    step branding_reload branding
    ;;
  relay-grant)
    step relay_grant_403 relay_grant_403
    ;;
  oauth-two-site)
    step oauth_two_site oauth_two_site
    ;;
  all)
    step http_checks http_checks
    step missing_secret missing_secret
    step build_spa build_spa
    step branding_reload branding
    step relay_grant_403 relay_grant_403
    ;;
esac

summary
