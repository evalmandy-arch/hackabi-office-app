#!/usr/bin/env bash
# Bake the live Home Office customizations into the release image.
#
# Runs at image build time against the apps installed in the base image
# (Frappe, Gameplan) and the pinned Raven checkout. Every step is idempotent
# and fails the build when an upstream anchor it patches has drifted.
set -euo pipefail

BENCH=${1:-/home/frappe/frappe-bench}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export BENCH_DIR="$BENCH"

if [ -f "$BENCH/apps/raven/raven/api/chat_stream.py" ]; then
  RAVEN="$BENCH/apps/raven"
  echo "== raven: Teams merge backend + native task UI"
  cp "$ROOT/raven/teams_api.py" "$RAVEN/raven/api/teams.py"
  cp "$ROOT/raven/setup_fields.py" "$RAVEN/raven/teams_merge_fields.py"
  mkdir -p "$RAVEN/apps/web/src/components/features/message/renderers" \
           "$RAVEN/apps/web/src/components/features/ChatInput" \
           "$RAVEN/apps/web/src/pages/profile"
  cp "$ROOT/raven/TaskMessageContent.tsx" \
     "$RAVEN/apps/web/src/components/features/message/renderers/TaskMessageContent.tsx"
  cp "$ROOT/raven/CreateTaskDialog.tsx" \
     "$RAVEN/apps/web/src/components/features/ChatInput/CreateTaskDialog.tsx"
  cp "$ROOT/raven/Profile.tsx" "$RAVEN/apps/web/src/pages/profile/Profile.tsx"
  python3 "$ROOT/raven/patch_raven_ui.py"
  python3 "$ROOT/raven/patch_raven_ui2.py"
  grep -q 'get_profile_links' "$RAVEN/raven/api/teams.py"
else
  echo "== raven: app absent (stand-in base); skipping"
fi

if [ -f "$BENCH/apps/gameplan/frontend/src/router.ts" ]; then
  echo "== gameplan: consolidated Profile redirect + shared theme"
  python3 "$ROOT/patch_gameplan_profile.py"
else
  echo "== gameplan: app absent (stand-in base); skipping"
fi

if [ -f "$BENCH/apps/frappe/frappe/integrations/oauth2.py" ]; then
  echo "== frappe: OAuth2 HTTPS redirect behind the proxy"
  python3 "$ROOT/patch_frappe_oauth.py"
fi

if [ -f "$BENCH/apps/frappe/frappe/flow/api/api.py" ]; then
  echo "== frappe: guest-whitelisted Flow availability GET"
  python3 "$ROOT/patch_flow_is_enabled.py" "$BENCH"
  echo "== frappe: multiple custom Flow providers"
  python3 "$ROOT/patch_flow_multiple_providers.py" "$BENCH"
  echo "== frappe: explicit Ask approval before gated Flow tools"
  python3 "$ROOT/patch_flow_approval_ask.py" "$BENCH"
  echo "== frappe: mobile bottom-sheet Flow dock"
  python3 "$ROOT/patch_flow_mobile_dock.py" "$BENCH"
fi

echo "== suite: trim lazy modulepreloads from the launcher shell"
if [ -f "$BENCH/apps/suite/suite/www/suite.html" ]; then
  python3 "$ROOT/patch_suite_preloads.py" "$BENCH"
fi
echo "== opendoc: defer Noto variable fonts on mobile"
if [ -d "$BENCH/apps/suite/suite/public/unified/opendoc" ]; then
  python3 "$ROOT/patch_opendoc_font_defer.py" "$BENCH"
fi

echo "apply_customizations: complete"
