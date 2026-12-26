# Deploy v0.1.0 (tenant #0 at desk.hackabi.com)

Prerequisites:
- All required gates green; tag `v0.1.0` published by the verified tag workflow
  (no `latest` in the deploy reference).
- Use the existing GHCR credentials already on the VPS (read-only where
  possible, masked in logs); rotation is deferred by owner instruction.
- PC holds `C:\Users\DELL\.config\home-office\backup-age.key` (age private key),
  the read-only SSH key `backup-readonly.key`, and
  `C:\Users\DELL\.ssh\migration_key` for authorized ops.
- CI rehearsal (`deploy-rehearsal`) is green on the same compose file and
  release image.

## 1. Install ho_tenant on office.internal

```bash
docker exec home-office-office-backend-1 bench --site office.internal install-app ho_tenant
docker exec home-office-office-backend-1 bench --site office.internal execute \
  frappe.db.set_value --args '["Website Settings","Website Settings","disable_signup",1]'
docker exec home-office-office-backend-1 bench --site office.internal execute \
  ho_tenant.setup.enforce_flow_guest_access_off
```

Initialise `HO Tenant Settings` with an **explicit** `enabled_apps` list that
excludes Mail (mail is out of launch scope; the launcher hides apps not listed):

```json
{
  "tenant_id": "<t_xxxxxxxxxxxx>",
  "tenant_name": "Home Office",
  "config_version": 1,
  "enabled_apps": ["drive", "writer", "sheets", "slides", "meet", "ai", "flow"]
}
```

Verify `public_config` returns that list (no `mail`), `ping` → `pong`, and
Flow has no public/guest agent after migrate.

## 2. Collab bootstrap (grant keys and relay environment)

Generate one Ed25519 key pair per tenant — private key **never** leaves the
site's encrypted config / SecretStore; the relay gets the public half only:

```python
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import base64
k = Ed25519PrivateKey.generate()
priv = base64.urlsafe_b64encode(k.private_bytes(
    serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption())).rstrip(b"=").decode()
pub_raw = base64.urlsafe_b64encode(k.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)).rstrip(b"=").decode()
```

In `/opt/home-office/.env` (mode 600) set:

```ini
COLLAB_SIGNING_KEYS={"k1":"<priv>"}
COLLAB_SIGNING_KID=k1
TENANT_ID=<t_xxxxxxxxxxxx>
SITE_URL=https://desk.hackabi.com
SITE_NAME=office.internal
GRANT_PUBLIC_KEY=<pub_raw>
```

Give `GRANT_PUBLIC_KEY` (32 raw bytes, unpadded base64url) to `opendoc-share`;
never put the private key in the relay service. Verify `ho_tenant.collab.issue_grant`
signs EdDSA JWTs whose `aud` uses `SITE_URL` + `/collab/rooms/<tid>:<doctype>:<name>`.

## 3. opendoc-share pinned by digest + /collab Traefik route

In `/opt/home-office/docker-compose.yml` (same file used by the CI rehearsal)
pin the service by digest, never a moving tag:

```yaml
  opendoc-share:
    image: ghcr.io/evalmandy-arch/opendoc-share@sha256:7cce2927ae5f1ae6d62e2968a3fc5c9fa591d8f7d6f06cdbfedd2c54124fc045
    environment:
      TENANT_ID: ${TENANT_ID}
      SITE_URL: ${SITE_URL}
      SITE_NAME: ${SITE_NAME}
      RELAY_PUBLIC_KEY: ${GRANT_PUBLIC_KEY}
    volumes:
      - opendoc_rooms:/var/lib/opendoc-rooms
    # Host nginx (443/80 with TLS) already forwards all paths to 127.0.0.1:8080
    # with WebSocket upgrade. The stack's own nginx in the release image handles
    # /collab (WebSocket upgrade + prefix stripping -> opendoc-share:8100),
    # copied from the /socket.io location by server/image_setup.py.
    labels:
      - "traefik.enable=false"
```

`scripts/deploy.sh` force-recreates `opendoc-share` along with the office
services. Confirm the compose image reference is a digest before deploy.

## 4. Fresh backup pulled to the PC and verified before deploy

```bash
# on VPS (authorized nightly backup; no service stops)
/opt/home-office/scripts/nightly_backup.sh
# on PC (read-only SSH key, newest encrypted archive)
powershell -File scripts/backup_pull.ps1
# on PC: decrypt, list contents, restore to scratch and decrypt one encrypted field
age -d -i C:/Users/DELL/.config/home-office/backup-age.key \
  -o - C:/Users/DELL/.config/home-office/mirror/home-office-<stamp>.age | tar -tf -
scripts/restore_proof.sh C:/Users/DELL/.config/home-office/mirror/home-office-<stamp>.age \
  C:/Users/DELL/.config/home-office/backup-age.key
```

**Do not proceed unless the archive decrypts, lists, and `restore_proof.sh`
exits 0.**

## 5. Deploy, verify, rollback

```bash
# copy updated scripts/compose/env to the VPS first (never build or test on VPS)
scp scripts/deploy.sh scripts/nightly_backup.sh scripts/verify_assets.sh \
  root@141.147.116.245:/opt/home-office/scripts/
ssh root@141.147.116.245 '/opt/home-office/scripts/deploy.sh ghcr.io/evalmandy-arch/hackabi-office-backend@sha256:<CI_DIGEST>'
```

`deploy.sh` refuses a moving tag, takes a fresh encrypted backup, pulls by
digest, updates `HO_IMAGE`, force-recreates the office services and
`opendoc-share`, runs `office-init` (migrate), and verifies `/api/method/ping`
30 times. On failure it restores the previous `HO_IMAGE` and references the DB
backup for restore.

**Rollback to previous digests**:

```bash
# restore the saved .env backup (contains previous HO_IMAGE), then:
cd /opt/home-office
docker compose up -d --force-recreate office-backend office-queue-long \
  office-queue-short office-scheduler office-websocket office-frontend opendoc-share
curl -s http://127.0.0.1:8080/api/method/ping
```

**Database restore if `office-init` migrated before failure**:

```bash
# On PC: decrypt the backup into a scratch directory, then copy the SQL.gz to VPS
age -d -i C:/Users/DELL/.config/home-office/backup-age.key -o - <archive>.age | tar xf -
scp <stamp>-database.sql.gz root@141.147.116.245:/tmp/
# On VPS (target the live site's DB name only after confirming it):
docker exec -i home-office-db-1 mariadb -uroot -p"$DB_ROOT_PASSWORD" <db_name> \
  < <(zcat /tmp/<stamp>-database.sql.gz)
docker exec home-office-office-backend-1 bench --site office.internal migrate
```

## 6. Post-deploy verification

1. `scripts/verify_assets.sh https://desk.hackabi.com` — every hashed asset URL
   and all three unified editor entry pages return 200.
2. Admin login with the rotated password stored in
   `/opt/home-office/admin-password.txt` (do not print the secret):
   `POST https://desk.hackabi.com/api/method/login` → 200, `/api/method/ping` → `pong`.
3. Create and delete a test Writer document through the authenticated API
   (assert create 200, file present, delete 200, file gone).
4. Two editor clients connecting through the relay with real grants:
   mint grants with `ho_tenant.collab.issue_grant` for one tenant and verify
   two WebSocket clients exchange an `ODC1` frame through `/collab`; a grant
   from another tenant, a read grant's write, and a forged client id are refused.

## 7. Secrets in logs

Secret rotation is deferred until the project is complete (owner instruction).
Use the existing GHCR credentials on the VPS without copying, printing or
logging them; mask them in all logs. The `secret-scan` CI job reports findings
(redacted) over the working tree and history without rotating anything.

## CI rehearsal

`.github/workflows/deploy-rehearsal.yml` runs steps 1–6 on a seeded scratch
stack using **the same `deploy/vps/docker-compose.yml` and release image**,
never the live VPS.
