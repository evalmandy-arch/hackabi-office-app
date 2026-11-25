# Office bench — separated from desk.hackabi.com

`office.hackabi.com` is served by a **second** Frappe bench running on the same
host, created 2026-11-16 when the desk and office products were split into
separate repositories (`hackabi-suite-app` for desk, `hackabi-office-app` for
office).

## Topology

| Host | Bench | Containers | Sites | Repos |
|---|---|---|---|---|
| desk.hackabi.com | *desk* (legacy) | `frappe-backend-1`, `frappe-frontend-1`, `frappe-queue-*`, `frappe-scheduler-1`, `frappe-websocket-1`, `frappe-cron-1` | `desk.hackabi.com`, `erp.hackabi.com` | `hackabi-suite-app` |
| office.hackabi.com | *office* | `office-backend-1`, `office-frontend-1`, `office-queue-*`, `office-scheduler-1`, `office-websocket-1` | `office.hackabi.com` | `hackabi-office-app` |
| both | shared | MariaDB `frappe-db-1`, Redis `frappe-redis-*`, Traefik `frappe-proxy-1` | (none shared) | — |

The two benches share the database server and Redis (just as the three sites
always did on one bench); what they do not share is image code, frontend
assets, or cookie state beyond what Redis serves transparently.

## Getting the office bench up from an image

The office bench runs the image `ghcr.io/evalmandy-arch/hackabi-office-backend`
built from **this** repository by `.github/workflows/container.yml`. A
recreation of the bench picks it up:

```bash
sudo -n docker compose -f office-compose.yml pull
sudo -n docker compose -f office-compose.yml up -d
```

`office_sites` is a Docker volume populated by cloning the old shared
`frappe_sites` volume and deleting from it every site that is not
`office.hackabi.com`.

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

## Duet and Sign (service-backed suite apps)

Two pinned upstream services are part of the suite. They are separate
compose services, not Frappe apps, and are reached by path on the office host:

| App | Path | Upstream (pinned in `server/unified_office/upstreams/upstreams.lock.json`) |
|---|---|---|
| Duet | `/duet` | `CopilotKit/OpenDuet` @ `55f1ef113584e748bc2abb7c0d8d97753e9748db` |
| Sign | `/sign` | `NYLLON-SOFTWARE/SignuDoc` @ `4d16b882ae87a227fccb062a03244a4399473606` |

Both appear on the apps dashboard and in every account's Admin ▸ Apps switches,
and their deployment state is shown on the Admin home page.

Install once on the server:

```bash
cd scripts/bench
cp .env.apps.example .env.apps          # fill in the keys
bash build-app-images.sh                # exact pins + /duet and /sign base paths
sudo -n docker compose -f office-apps-compose.yml --env-file .env.apps up -d
```

Duet needs a CopilotKit Intelligence key and a model key; its service is in the
`duet` compose profile, so it only starts with
`docker compose ... --profile duet up -d`. SignuDoc runs with `EMAIL_DRIVER=capture`
until `SIGN_EMAIL_DRIVER=resend` and `SIGN_RESEND_API_KEY` are set — that is the
production-signing switch. Its seal key is generated on first use and kept in
the database; keep `SIGN_AUTH_SECRET` stable across redeploys.

Then mirror the keys into site config so the Admin status cards read Ready:

```bash
sudo -n docker exec -it office-backend-1 bench --site office.hackabi.com set-config suite_duet_intelligence_key '<key>'
sudo -n docker exec -it office-backend-1 bench --site office.hackabi.com set-config suite_duet_model_key '<key>'
sudo -n docker exec -it office-backend-1 bench --site office.hackabi.com set-config suite_duet_url 'http://office-duet:3010'
sudo -n docker exec -it office-backend-1 bench --site office.hackabi.com set-config suite_sign_url 'http://office-signudoc:3000'
```

SignuDoc's Admin status follows the same rule as `suite.drive.api.office`:
either the service URL or `suite_sign_resend_key` is enough. Capture mode needs
no Resend key, so `suite_sign_url` alone reports a ready service.

Traefik routers with priority 30 take `/duet` and `/sign` ahead of the SPA's
Host-only router. `app_services()` in `suite/suite_core/desk_admin.py` reports
`Ready`, `Needs setup` or `Offline` from those config keys and a short internal
probe; a service being down never blocks the Admin console.

Note: once Traefik sends a path straight to the upstream service, the SPA no
longer sees the request. The per-account Admin switches therefore guard the
launcher and the setup routes, but not a direct `/duet` or `/sign` URL. Enforce
that at the edge (Traefik `forwardAuth` against a Frappe session/access check)
before relying on the switches as an access-control boundary.

## Verification

`verify-office-bench.sh` health-checks the office bench: containers up, site
present, engine assets resolve, API answers.
Run it before and after any bench operation.

```bash
sudo -n bash /tmp/verify-office-bench.sh
```
