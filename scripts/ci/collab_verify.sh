#!/usr/bin/env bash
# T0.4 collaboration gate, run identically in CI (container.yml collab-verify)
# and locally (`make collab-verify`).
#
# No services are needed: the relay's grant/config/room/session logic is tested
# with node:test, and the suite's grant issuer with unittest.
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$ROOT" || exit 1
# shellcheck source=lib.sh
. "$HERE/lib.sh"

print_commit

relay_tests() {
  ( cd server/unified_office/services/opendoc-share && node --test test/*.test.mjs )
}

suite_tests() {
  python3 -m unittest tests.test_ho_tenant_collab tests.test_ho_tenant_oauth tests.test_allowlist
}

lint() {
  python3 scripts/check_no_hardcoded_hosts.py
}

# Two copies of the relay exist: `share/` is the one the README and
# scripts/bench/recreate-opendoc-share.sh deploy; `services/opendoc-share/` is
# the copy the tests run. Keep their tenant configuration in step.
relay_copy_parity() {
  local file pattern
  for file in server/unified_office/share/app.mjs server/unified_office/services/opendoc-share/app.mjs; do
    if grep -qE 'office\.hackabi\.com|http://backend:8000' "$file"; then  # ho-host-allow: checks such hosts are absent
      echo "$file still contains a fixed host"
      return 1
    fi
  done
  for pattern in 'process\.env\.TENANT_ID' 'process\.env\.SITE_URL' 'process\.env\.SITE_NAME'; do
    grep -qE "$pattern" server/unified_office/share/app.mjs || {
      echo "share/app.mjs lacks $pattern"
      return 1
    }
  done
  for pattern in 'relayConfig\(' 'CONFIG\.tenantId'; do
    grep -qE "$pattern" server/unified_office/services/opendoc-share/app.mjs || {
      echo "services/opendoc-share/app.mjs lacks $pattern"
      return 1
    }
  done
  echo "both relay copies are tenant-configured"
}

step relay_grant_config_room_session relay_tests
step suite_grant_issuer suite_tests
step relay_copy_parity relay_copy_parity
step host_lint_no_t0_4_allowlist lint

summary
