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

## Verification

`verify-office-bench.sh` health-checks the office bench: containers up, site
present, engine assets resolve, API answers.
Run it before and after any bench operation.

```bash
sudo -n bash /tmp/verify-office-bench.sh
```
