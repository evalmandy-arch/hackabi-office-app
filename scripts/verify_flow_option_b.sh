#!/usr/bin/env bash
# Post-cutover verification for Flow Option B (Track C) on the live stack.
# Never prints secrets. Run on the VPS after deploy.sh + post_deploy_verify.sh.
set -uo pipefail
STACK_DIR=${STACK_DIR:-/opt/home-office}
ENV_FILE=$STACK_DIR/.env
COMPOSE="docker compose --project-directory $STACK_DIR -f $STACK_DIR/docker-compose.yml"
BACKEND=home-office-office-backend-1
FLOW_USER=${FLOW_USER:-moses@hackabi.com}
FAILED=0

env_val() {
  awk -v k="$1" 'index($0, k "=") == 1 { print substr($0, index($0, "=") + 1); exit }' "$ENV_FILE"
}
ADAPTER_TOKEN=$(env_val HO_FLOW_ADAPTER_TOKEN)
FLOW_SECRET=$(env_val FLOW_SERVER_SECRET)
SITE=$(env_val HO_SITE)

fail() { echo "FAIL: $*"; FAILED=1; }
pass() { echo "PASS: $*"; }

echo "== Flow daemon and adapter containers"
for svc in office-flow flow-ai-adapter; do
  state=$($COMPOSE ps -q "$svc" >/dev/null && docker inspect -f '{{.State.Status}}' "$($COMPOSE ps -q "$svc")" 2>/dev/null || true)
  [ "$state" = "running" ] && pass "$svc running" || fail "$svc status=$state"
done
docker exec "$BACKEND" test -S /home/frappe/frappe-bench/flow-server/flow.sock \
  && pass "flow.sock visible to office-backend" || fail "flow.sock missing in office-backend"

echo "== adapter health (over compose network from office-backend)"
docker exec -e ADAPTER_TOKEN="$ADAPTER_TOKEN" "$BACKEND" python3 - <<'PY' || fail "adapter health"
import json, urllib.request
try:
    with urllib.request.urlopen("http://ho-flow-ai-adapter:4010/health", timeout=10) as r:
        data = json.loads(r.read().decode())
    assert data.get("ok") and data.get("model") == "GLM-4.7-Flash", data
    print("PASS: adapter /health reports GLM-4.7-Flash")
except Exception as e:
    raise SystemExit(f"adapter health failed: {e}")
PY

echo "== configure Suite AI Settings (exact model, adapter URL, token from .env)"
docker exec -i -w /home/frappe/frappe-bench/sites \
  -e HO_FLOW_ADAPTER_TOKEN="$ADAPTER_TOKEN" \
  "$BACKEND" /home/frappe/frappe-bench/env/bin/python - \
  < "$STACK_DIR/scripts/configure_flow_ai.py" || fail "configure_flow_ai.py"

echo "== direct adapter call as end user (real Flow session + GLM-4.7-Flash)"
docker exec -e ADAPTER_TOKEN="$ADAPTER_TOKEN" -e FLOW_USER="$FLOW_USER" -e SITE="$SITE" \
  "$BACKEND" python3 - <<'PY' || fail "direct adapter call"
import json, os, urllib.error, urllib.request
body = {
    "model": "GLM-4.7-Flash", "tenant_id": os.environ["SITE"],
    "user": os.environ["FLOW_USER"], "doc": "verify-doc",
    "messages": [{"role": "user", "content": "Reply with exactly: FLOW OK"}],
}
req = urllib.request.Request(
    "http://ho-flow-ai-adapter:4010/v1/chat/completions",
    data=json.dumps(body).encode(), method="POST",
    headers={"Authorization": "Bearer " + os.environ["ADAPTER_TOKEN"], "Content-Type": "application/json"},
)
try:
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.loads(r.read().decode())
except urllib.error.HTTPError as e:
    raise SystemExit(f"chat/completions HTTP {e.code}: {e.read().decode()[:300]}")
assert data.get("object") == "chat.completion", data
text = data["choices"][0]["message"].get("content") or ""
print("PASS: completion shape, usage=", data.get("usage"), "reply=", text[:120].replace("\n", " "))
PY

echo "== auto-approve forbidden"
docker exec -e ADAPTER_TOKEN="$ADAPTER_TOKEN" -e FLOW_USER="$FLOW_USER" \
  "$BACKEND" python3 - <<'PY' || fail "auto-approve check"
import json, os, urllib.error, urllib.request
body = {"model": "GLM-4.7-Flash", "user": os.environ["FLOW_USER"], "doc": "verify-doc",
        "auto_approve": True, "messages": [{"role": "user", "content": "hi"}]}
req = urllib.request.Request(
    "http://ho-flow-ai-adapter:4010/v1/chat/completions",
    data=json.dumps(body).encode(), method="POST",
    headers={"Authorization": "Bearer " + os.environ["ADAPTER_TOKEN"], "Content-Type": "application/json"},
)
try:
    with urllib.request.urlopen(req, timeout=20) as r:
        raise SystemExit(f"expected 403, got {r.status}")
except urllib.error.HTTPError as e:
    assert e.code == 403, f"expected 403, got {e.code}"
    print("PASS: auto_approve rejected (403)")
PY

echo "== Flow Agent / Model / Provider and Suite AI Settings in site DB"
docker exec -i -w /home/frappe/frappe-bench/sites \
  "$BACKEND" /home/frappe/frappe-bench/env/bin/python - <<'PY' || fail "site DB check"
import frappe
frappe.init(site="office.internal", sites_path="."); frappe.connect()
agent = frappe.get_doc("Flow Agent", "Editor Assistant")
assert agent.enabled == 1 and agent.model == "Z.ai", "Editor Assistant agent/model mismatch"
model = frappe.get_doc("Flow Model", "Z.ai")
assert model.model_id == "custom_openai/GLM-4.7-Flash" and model.enabled == 1, "Flow Model mismatch"
provider = frappe.get_doc("Flow Provider", "custom_openai")
assert provider.enabled == 1 and provider.get_password("api_key", raise_exception=False), "Flow Provider mismatch"
settings = frappe.get_single("Suite AI Settings")
assert settings.enabled == 1 and settings.model == "GLM-4.7-Flash", "Suite AI Settings mismatch"
assert settings.gateway_url == "http://ho-flow-ai-adapter:4010", "gateway_url mismatch"
assert not settings.allow_user_byok, "personal AI keys must be disabled (single AI architecture)"
assert settings.get_password("gateway_key", raise_exception=False), "gateway_key missing"
print("PASS: Editor Assistant, Z.ai model, custom_openai provider and Suite AI Settings consistent")
PY

echo "== editor AI gateway call as end user (Suite AI Log + per-document Flow session)"
docker exec -i -w /home/frappe/frappe-bench/sites \
  "$BACKEND" /home/frappe/frappe-bench/env/bin/python - <<PY || fail "gateway end-user call"
import frappe
frappe.init(site="office.internal", sites_path="."); frappe.connect()
frappe.session.user = "$FLOW_USER"
from suite.suite_core.ai import gateway
result = gateway.complete(
    [{"role": "system", "content": "Reply briefly."},
     {"role": "user", "content": "Say: SUITE FLOW OK"}],
    workflow="verify_flow_option_b", user="$FLOW_USER",
)
assert result.get("text"), "empty text from gateway"
print("PASS: gateway.complete returned", len(result["text"]), "chars, usage=", result.get("usage", {}).get("total_tokens", 0))
PY

[ "$FAILED" -eq 0 ] && echo "FLOW OPTION B VERIFICATION: PASS" || echo "FLOW OPTION B VERIFICATION: FAILED"
exit "$FAILED"
