#!/usr/bin/env bash
# Apply all owned patches to a Frappe bench / source tree.
# Used identically by server/Dockerfile (image build) and the CI bench.
#
# Usage: scripts/apply_patches.sh <bench-dir>
#   bench-dir contains apps/frappe/frappe/flow/launcher.py
set -euo pipefail

BENCH=${1:?usage: apply_patches.sh <bench-dir>}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
LAUNCHER="$BENCH/apps/frappe/frappe/flow/launcher.py"

if [ ! -f "$LAUNCHER" ]; then
  echo "apply_patches: no launcher.py at $LAUNCHER" >&2
  exit 1
fi
python3 "$ROOT/scripts/patch_flow_launcher.py" "$LAUNCHER"
