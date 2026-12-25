#!/usr/bin/env bash
# T0.7 two-tenant end-to-end gate in CI (stub relay).
#   - hosts-file DNS for two tenant origins, same built SPA artifact
#   - different branding / tenant config per site via signed apply_config
#   - Playwright smoke suite per tenant + cross-tenant isolation spec
#   - stub relay verifies tenant-scoped grants; cross-tenant grants are refused
# Release blockers (real binary two-client, real arm64 base, instrumented
# mobile test) are recorded in docs/T0.7_RELEASE_BLOCKERS.md.
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$ROOT" || exit 1

FRAPPE_SHA=${FRAPPE_SHA:-d55593311f2767abf58c3ed588f69f0a24b249d8}
BENCH_DIR=${BENCH_DIR:-$ROOT/frappe-bench}
PYTHON=${PYTHON:-python}
DB_HOST=${DB_HOST:-127.0.0.1}
DB_PORT=${DB_PORT:-3306}
DB_ROOT_PASSWORD=${DB_ROOT_PASSWORD:-t0-verify}
REDIS_URL=${REDIS_URL:-redis://127.0.0.1:6379}
BASE=http://127.0.0.1:8000

SITE_A=ta.t07.internal
SITE_B=tb.t07.internal
HOST_A=a.t07.test
HOST_B=b.t07.test
TENANT_A=t_07aaaaaaaaaa
TENANT_B=t_07bbbbbbbbbb
SECRET_A=t0-7-secret-a
SECRET_B=t0-7-secret-b
SPA_ORIGIN=http://127.0.0.1:4173

RESULTS_FILE=$(mktemp)
trap 'rm -f "$RESULTS_FILE"' EXIT
step() {
  local name=$1 start=$SECONDS rc
  shift
  echo "::group::$name"
  "$@"
  rc=$?
  echo "::endgroup::"
  if [ "$rc" -eq 0 ]; then printf 'PASS\t%s\t%ss\n' "$name" "$((SECONDS-start))" | tee -a "$RESULTS_FILE"
  else printf 'FAIL\t%s\t%ss\trc=%s\n' "$name" "$((SECONDS-start))" "$rc" | tee -a "$RESULTS_FILE"; fi
  return $rc
}
summary() {
  local rc=0
  echo '### T0.7 two-tenant summary'
  while IFS=$'\t' read -r status name time; do
    echo "| $name | $status $time |"
    [ "$status" = PASS ] || rc=1
  done < "$RESULTS_FILE"
  [ "$rc" -eq 0 ] && echo 'overall: PASS' || echo 'overall: FAIL'
  return $rc
}

install_frappe() {
  command -v git >/dev/null && command -v "$PYTHON" >/dev/null || return 1
  if [ ! -d /tmp/frappe/.git ]; then
    local attempt
    for attempt in 1 2 3; do
      rm -rf /tmp/frappe && mkdir -p /tmp/frappe
      if git -C /tmp/frappe init --quiet &&
        git -C /tmp/frappe remote add origin https://github.com/frappe/frappe &&
        git -C /tmp/frappe -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 \
          fetch --quiet --depth 1 origin "$FRAPPE_SHA" &&
        git -C /tmp/frappe checkout --quiet FETCH_HEAD; then break; fi
      sleep 10
    done
  fi
  test "$(git -C /tmp/frappe rev-parse HEAD)" = "$FRAPPE_SHA" || return 1
  "$PYTHON" -m pip install --upgrade pip >/dev/null || return 1
  "$PYTHON" -m pip install frappe-bench >/dev/null || return 1
  if [ ! -d "$BENCH_DIR" ]; then
    bench init --skip-assets --skip-redis-config-generation \
      --frappe-path /tmp/frappe --python "$PYTHON" "$BENCH_DIR" || return 1
  fi
  echo "$(dirname "$(command -v "$PYTHON")")/bench" > "$BENCH_DIR/.bench-bin"
}
bench_bin() { cat "$BENCH_DIR/.bench-bin"; }

configure_bench() {
  (
    cd "$BENCH_DIR" || exit 1
    b=$(bench_bin)
    "$b" set-config -g db_host "$DB_HOST" &&
      "$b" set-config -gp db_port "$DB_PORT" &&
      "$b" set-config -g redis_cache "$REDIS_URL" &&
      "$b" set-config -g redis_queue "$REDIS_URL" &&
      "$b" set-config -g redis_socketio "$REDIS_URL"
  )
}

hosts_dns() {
  # Explicit hosts-file DNS for the two tenant origins.
  if ! getent hosts "$HOST_A" >/dev/null 2>&1 || ! getent hosts "$HOST_B" >/dev/null 2>&1; then
    printf '127.0.0.1 %s %s\n' "$HOST_A" "$HOST_B" | sudo tee -a /etc/hosts >/dev/null
  fi
  getent hosts "$HOST_A" "$HOST_B"
}

setup_sites() {
  (
    cd "$BENCH_DIR" || exit 1
    b=$(bench_bin)
    rm -rf apps/ho_tenant
    cp -r "$ROOT/server/ho_tenant" apps/ho_tenant || exit 1
    grep -qx ho_tenant sites/apps.txt || printf '\nho_tenant\n' >> sites/apps.txt
    sp=$(env/bin/python -c 'import site; print(site.getsitepackages()[0])')
    echo "$PWD/apps/ho_tenant" > "$sp/ho_tenant.pth"
    for pair in "$SITE_A:$TENANT_A:$SECRET_A" "$SITE_B:$TENANT_B:$SECRET_B"; do
      IFS=: read -r site tenant secret <<< "$pair"
      [ -d "sites/$site" ] || "$b" new-site "$site" --db-root-username root \
        --db-root-password "$DB_ROOT_PASSWORD" --admin-password t0-verify --no-mariadb-socket || exit 1
      "$b" --site "$site" install-app ho_tenant || exit 1
      "$b" --site "$site" set-config ho_tenant_agent_secret "$secret" || exit 1
      env/bin/python - "$site" "$tenant" <<'PY'
import sys, frappe
site, tenant = sys.argv[1], sys.argv[2]
frappe.init(site=site, sites_path="sites"); frappe.connect()
doc = frappe.get_doc("HO Tenant Settings")
doc.tenant_id = tenant
doc.tenant_name = "Tenant Alpha" if tenant.endswith("a") else "Tenant Beta"
doc.config_version = 1
doc.save(ignore_permissions=True); frappe.db.commit()
PY
    done
  )
}

apply_branding() {
  "$PYTHON" - <<'PY'
import hashlib, hmac, json, time, urllib.request
pairs = [
    ("ta.t07.internal", "t_07aaaaaaaaaa", "t0-7-secret-a", "Tenant Alpha", "#112233"),
    ("tb.t07.internal", "t_07bbbbbbbbbb", "t0-7-secret-b", "Tenant Beta", "#445566"),
]
for site, tenant, secret, name, primary in pairs:
    body = json.dumps({"tenant_id": tenant, "timestamp": int(time.time()), "config_version": 2,
                       "branding": {"product_name": name, "primary": primary}}).encode()
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/method/ho_tenant.api.apply_config", data=body, method="POST",
        headers={"Content-Type": "application/json", "X-HO-Signature": sig, "X-Frappe-Site-Name": site})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 200, (site, resp.status)
    except urllib.error.HTTPError as exc:
        print("apply_config failed:", site, exc.code, exc.read().decode(errors="replace"))
        raise
    print(site, name, "branding applied")
PY
}

build_and_serve() {
  (
    cd "$ROOT/server" || exit 1
    yarn config set network-timeout 600000 -g >/dev/null 2>&1 || true
    yarn install --frozen-lockfile >/dev/null && yarn build >/dev/null || exit 1
  )
  (
    cd "$BENCH_DIR" || exit 1
    pkill -f 'serve --port 8000' >/dev/null 2>&1 || true
    nohup "$(bench_bin)" serve --port 8000 --noreload > /tmp/t07-serve.log 2>&1 &
    for _ in $(seq 1 30); do
      if curl -sf --max-time 5 -H "X-Frappe-Site-Name: $SITE_A" "$BASE/api/method/ping" >/dev/null; then exit 0; fi
      sleep 2
    done
    tail -30 /tmp/t07-serve.log
    exit 1
  )
}

install_playwright() {
  local tools
  tools=$(mktemp -d)
  (
    cd "$tools" || exit 1
    npm init -y >/dev/null && npm install --no-audit --no-fund @playwright/test >/dev/null &&
      npx playwright install chromium >/dev/null || exit 1
    for package in @playwright playwright playwright-core; do
      if [ -d "$tools/node_modules/$package" ]; then
        rm -rf "$ROOT/server/frontend/node_modules/$package"
        cp -r "$tools/node_modules/$package" "$ROOT/server/frontend/node_modules/$package"
      fi
    done
  )
}

playwright_smoke() {
  local site=$1 tenant=$2 secret=$3 host=$4 spec=$5
  (
    cd "$ROOT/server/frontend" || exit 1
    HO_API_BASE=$BASE HO_SITE=$site HO_TENANT_ID=$tenant HO_SECRET=$secret HO_HOST=$host \
      HO_SITE_A=$SITE_A HO_SITE_B=$SITE_B HO_HOST_A=$HOST_A HO_HOST_B=$HOST_B \
      HO_SECRET_A=$SECRET_A HO_SECRET_B=$SECRET_B \
      HO_TENANT_A='t_07aaaaaaaaaa' HO_TENANT_B='t_07bbbbbbbbbb' \
      node ./node_modules/@playwright/test/cli.js test --config playwright.tenant.config.ts "$spec"
  )
}

stub_relay_check() {
  "$PYTHON" "$HERE/stub_relay.py" --tenant "$TENANT_A" --secret "$SECRET_A" --port 19001 >/tmp/relay-a.log 2>&1 &
  pid_a=$!
  "$PYTHON" "$HERE/stub_relay.py" --tenant "$TENANT_B" --secret "$SECRET_B" --port 19002 >/tmp/relay-b.log 2>&1 &
  pid_b=$!
  trap 'kill $pid_a $pid_b 2>/dev/null || true' RETURN
  for _ in $(seq 1 20); do
    curl -sf http://127.0.0.1:19001/health >/dev/null && curl -sf http://127.0.0.1:19002/health >/dev/null && break
    sleep 0.5
  done
  "$PYTHON" - <<'PY'
import json, urllib.error, urllib.request
def post(port, tenant):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/grant",
        data=json.dumps({"tenant_id": tenant, "doc": "doc-1"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r: return json.loads(r.read())["grant"]
def check(port, grant):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/collab", headers={"X-HO-Grant": grant})
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return r.status
    except urllib.error.HTTPError as e: return e.code
ga = post(19001, "t_07aaaaaaaaaa")
gb = post(19002, "t_07bbbbbbbbbb")
assert check(19001, ga) == 200 and check(19002, gb) == 200
assert check(19002, ga) == 403 and check(19001, gb) == 403, "cross-tenant grant leaked"
print("stub relay: own grants 200, cross-tenant grants 403")
PY
}

step hosts_dns hosts_dns
step install_frappe install_frappe
step configure_bench configure_bench
step setup_sites setup_sites
step build_and_serve build_and_serve
step apply_branding apply_branding
step install_playwright install_playwright
step playwright_tenant_a playwright_smoke "$SITE_A" "$TENANT_A" "$SECRET_A" "$HOST_A" e2e-tenant/branding.spec.ts
step playwright_tenant_b playwright_smoke "$SITE_B" "$TENANT_B" "$SECRET_B" "$HOST_B" e2e-tenant/branding.spec.ts
step playwright_two_tenant playwright_smoke "$SITE_A" "$TENANT_A" "$SECRET_A" "$HOST_A" e2e-tenant/two_tenant.spec.ts
step stub_relay stub_relay_check
summary
