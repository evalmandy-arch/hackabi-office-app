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
  ( cd server/unified_office/share && node --test test/*.test.mjs )
}

suite_tests() {
  python3 -m unittest tests.test_ho_tenant_collab tests.test_ho_tenant_oauth tests.test_allowlist
}

lint() {
  python3 scripts/check_no_hardcoded_hosts.py
}

# One relay implementation: share/ is the copy the README deploys. The
# duplicate under services/ was removed, and this fails if it comes back.
single_relay_copy() {
  test -f server/unified_office/share/app.mjs || { echo "share/app.mjs is missing"; return 1; }
  test -f server/unified_office/share/lib/grant.mjs || { echo "grant verifier is missing"; return 1; }
  if [ -e server/unified_office/services/opendoc-share/app.mjs ]; then
    echo "a second relay copy exists under services/opendoc-share"
    return 1
  fi
  echo "one relay implementation: server/unified_office/share"
}

step relay_grant_config_room_session relay_tests
step suite_grant_issuer suite_tests
step single_relay_copy single_relay_copy
step relay_image_ships_tested_code bash "$HERE/relay_image_proof.sh"
step host_lint_no_t0_4_allowlist lint

summary
