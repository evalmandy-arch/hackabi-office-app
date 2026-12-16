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

step relay_grant_config_room_session relay_tests
step suite_grant_issuer suite_tests
step host_lint_no_t0_4_allowlist lint

summary
