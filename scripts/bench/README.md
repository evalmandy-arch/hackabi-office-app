# Office bench — separated from tenant.localtest.me

`tenant.localtest.me` is served by a **second** Frappe bench running on the same
host, created 2026-11-16 when the desk and office products were split into
separate repositories (`hackabi-suite-app` for desk, `hackabi-office-app` for
office).

## Topology

| Host | Bench | Containers | Sites | Repos |
|---|---|---|---|---|
| tenant.localtest.me | *desk* (legacy) | `frappe-backend-1`, `frappe-frontend-1`, `frappe-queue-*`, `frappe-scheduler-1`, `frappe-websocket-1`, `frappe-cron-1` | `tenant.localtest.me`, `erp.hackabi.com` | `hackabi-suite-app` |
| tenant.localtest.me | *office* | `office-backend-1`, `office-frontend-1`, `office-queue-*`, `office-scheduler-1`, `office-websocket-1` | `tenant.localtest.me` | `hackabi-office-app` |
| both | shared | MariaDB `frappe-db-1`, Redis `frappe-redis-*`, Traefik `frappe-proxy-1` | (none shared) | — |

The two benches share the database server and Redis (just as the three sites
always did on one bench); what they do not share is image code, frontend
assets, or cookie state beyond what Redis serves transparently.

## Getting the office bench up from an image

The office bench runs the image `ghcr.io/evalmandy-arch/hackabi-office-backend`
built from **this** repository by `.github/workflows/container.yml`. Since T0.1
it is referenced by the immutable release tag in `VERSION` (currently
`v0.1.0`), overridable with `HO_IMAGE_TAG`; cells must never use `latest`. A
recreation of the bench picks it up:

```bash
HO_IMAGE_TAG="v$(cat VERSION)" sudo -n docker compose -f office-compose.yml pull
HO_IMAGE_TAG="v$(cat VERSION)" sudo -n docker compose -f office-compose.yml up -d
```

`office_sites` is a Docker volume populated by cloning the old shared
`frappe_sites` volume and deleting from it every site that is not
`tenant.localtest.me`.

## What the image contains and what it must contain

The host was originally built as one shared bench and one shared image, with
the office-specific code overlaid at runtime. The exact procedure (docker cp
of every file the image lacked) is recorded in `overlay-office.sh` and
`overlay-fe.sh` for emergency only — the office image is supposed to make
those unnecessary. Until the image is re-built or re-tagged, the office bench
is not reproducible: if the container is recreated before the image is ready,
the office-specific Python breaks.

## Hard invariants the separation is supposed to give

- desk must never be served an `/writer/docx/*` or `/assets/unified/*` route.
- desk CI must never help office CI, and the two images must not swap.
- recreating an office container must be safe for desk.
- recreating a desk container must be safe for office.
- neither bench may share a filesystem image.
- neither bench may bootstrap from the other's volume, bind mount, or cache.

Any future work that violates these is working against an explicit decision,
not an oversight.

## Deploying

Deploy the office SPA with the same `suite-spa` GitHub artifact the desk bench
uses:

```bash
bash /tmp/deploy-assets-office.sh <spa.tgz>   # NOT ./scripts/... on the server
```

The desk script is `/tmp/deploy-assets-desk.sh` and targets the desk bench by
explicit container name; deploying there never touches `office-*`.

## Sign (service-backed suite app)

One pinned upstream service is part of the suite. It is a separate compose
service, not a Frappe app, and is reached by path on the office host:

| App | Path | Upstream (pinned in `server/unified_office/upstreams/upstreams.lock.json`) |
|---|---|---|
| Sign | `/sign` | `NYLLON-SOFTWARE/SignuDoc` @ `4d16b882ae87a227fccb062a03244a4399473606` |

It appears on the apps dashboard and in every account's Admin ▸ Apps switches,
and its deployment state is shown on the Admin home page.

Install once on the server:

```bash
cd scripts/bench
cp .env.apps.example .env.apps          # fill in the secrets
bash build-app-images.sh                # exact pin + /sign base path
sudo -n docker compose -f office-apps-compose.yml --env-file .env.apps up -d
```

SignuDoc runs with `EMAIL_DRIVER=capture` until a real provider is selected:
`SIGN_EMAIL_DRIVER=resend` with `SIGN_RESEND_API_KEY`, or
`EMAIL_DRIVER=smtp` with the `SMTP_*` keys in `.env.apps`. SMTP sends through
the Suite's Frappe Mail / Stalwart relay (`mail.hackabi.com:587`, STARTTLS);
see `server/unified_office/docs/SIGNUDOC-MAIL.md`. The build script applies
`server/unified_office/patches/signudoc/0001-smtp-email-driver.patch` on top
of the exact pin. Its seal key is generated on first use and kept in
the database; keep `SIGN_AUTH_SECRET` stable across redeploys.

Then mirror the keys into site config so the Admin status cards read Ready:

```bash
sudo -n docker exec -it office-backend-1 bench --site tenant.localtest.me set-config suite_sign_url 'http://office-signudoc:3000'
```

SignuDoc's Admin status follows the same rule as `suite.drive.api.office`:
either the service URL or `suite_sign_resend_key` is enough. Capture mode needs
no Resend key, so `suite_sign_url` alone reports a ready service.

The Traefik router with priority 30 takes `/sign` ahead of the SPA's Host-only
router. `app_services()` in `suite/suite_core/desk_admin.py` reports
`Ready`, `Needs setup` or `Offline` from those config keys and a short internal
probe; a service being down never blocks the Admin console.

The router carries a Traefik `forwardAuth` middleware. It calls
`suite.suite_core.api.service_gate` on the Frappe backend, which returns 401
for a guest and 403 when the account has that app disabled. The SPA's switches
and the edge gate therefore agree. The `office-app-host` middleware restores
the site's Host header so Frappe resolves `tenant.localtest.me` correctly.

## Booking (book.hackabi.com)

Tymeslot has no subpath support, so it runs on its own hostname. Add a DNS A
record `book.hackabi.com -> <server IP>` before deploying. The tile in the
Suite launcher links to `https://book.hackabi.com`. Deployed with:

```bash
cp scripts/bench/.env.tymeslot.example /home/ubuntu/tymeslot/.env.tymeslot
# fill in the secrets, then:
docker compose -f tymeslot-compose.yml --env-file .env.tymeslot up -d
```

It sends through the same Frappe Mail relay (`SMTP_HOST=mail.hackabi.com:587`,
STARTTLS) using a Stalwart mailbox. Its two-way calendar sync uses the CalDAV
endpoint Frappe Mail already exposes at `https://mail.hackabi.com/dav/cal/`
with those same mailbox credentials; `ALLOW_PRIVATE_IPS_FOR_CALENDAR` is needed
because both services run on this host. In Tymeslot add a generic CalDAV
integration with server URL `https://mail.hackabi.com`, the mailbox address as
username, and its password, then choose the calendar to sync under
Dashboard → Integrations → Calendars. Bookings go to that calendar and its
events block conflicting slots.

SignuDoc uses the same SMTP relay through its added `smtp` email driver (see
`server/unified_office/docs/SIGNUDOC-MAIL.md`).

## Verification

`verify-office-bench.sh` health-checks the office bench: containers up, site
present, engine assets resolve, API answers.
Run it before and after any bench operation.

```bash
sudo -n bash /tmp/verify-office-bench.sh
```
