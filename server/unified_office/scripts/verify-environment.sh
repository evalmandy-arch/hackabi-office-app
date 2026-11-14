#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -m compileall -q "$ROOT/unified_office"
python3 -m json.tool "$ROOT/unified_office/unified_office/doctype/office_document/office_document.json" >/dev/null
python3 -m json.tool "$ROOT/unified_office/unified_office/doctype/office_signing_envelope/office_signing_envelope.json" >/dev/null
python3 -m json.tool "$ROOT/upstreams/sources.json" >/dev/null
bash -n "$ROOT/scripts/fetch-upstreams.sh"
node --version
npm --version
printf 'Static scaffold checks passed. Frontend dependency installation/build has not been run.\n'
