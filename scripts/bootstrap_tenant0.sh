#!/usr/bin/env bash
# Tenant #0 collab + ho_tenant bootstrap on the live stack (run once before deploy).
# Never prints private keys.
set -euo pipefail
cd /opt/home-office
CONTAINER=home-office-office-backend-1
SITE=office.internal

echo "== ho_tenant install and settings (explicit enabled_apps excludes Mail)"
docker exec "$CONTAINER" bench --site "$SITE" install-app ho_tenant || true
docker exec -i "$CONTAINER" \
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
print("ho_tenant settings saved; signup off")
PY
docker exec "$CONTAINER" bench --site "$SITE" execute ho_tenant.setup.enforce_flow_guest_access_off

echo "== collab key pair (private stays in .env, public to relay)"
python3 - <<'PY'
import base64, json, os, re
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
env_path = Path("/opt/home-office/.env")
text = env_path.read_text()
def get(key):
    m = re.search(rf"^{key}=(.*)$", text, re.M)
    return m.group(1).strip() if m else ""
priv = get("COLLAB_SIGNING_KEYS")
if not priv:
    k = Ed25519PrivateKey.generate()
    der = k.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                          serialization.NoEncryption())
    priv = json.dumps({"k1": base64.urlsafe_b64encode(der).rstrip(b"=").decode()})
    text += f"\nCOLLAB_SIGNING_KEYS={priv}\nCOLLAB_SIGNING_KID=k1\n"
    env_path.write_text(text)
    os.chmod(env_path, 0o600)
keys = json.loads(priv)
der = base64.urlsafe_b64decode(keys["k1"] + "==")
k = serialization.load_der_private_key(der, password=None)
pub = base64.urlsafe_b64encode(k.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)).rstrip(b"=").decode()
if not get("GRANT_PUBLIC_KEY"):
    with env_path.open("a") as f:
        f.write(f"GRANT_PUBLIC_KEY={pub}\n")
        f.write("TENANT_ID=t_07aaaaaaaaaa\n")
        f.write("SITE_URL=https://desk.hackabi.com\n")
        f.write("SITE_NAME=office.internal\n")
        f.write("HO_RELAY_IMAGE=ghcr.io/evalmandy-arch/opendoc-share@sha256:86110558721b28b7ffc1989ffb00c1e24aa3680d5a004db028535611e1e39c95\n")
    os.chmod(env_path, 0o600)
print("collab bootstrap complete (key material not printed)")
PY
docker exec "$CONTAINER" bench --site "$SITE" set-config collab_signing_keys "$(grep '^COLLAB_SIGNING_KEYS=' .env | cut -d= -f2-)"
docker exec "$CONTAINER" bench --site "$SITE" set-config collab_signing_kid k1
echo "BOOTSTRAP: PASS"
