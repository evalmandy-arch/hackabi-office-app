# Home Office — customised Suite app

This folder holds **everything that is customised** for Home Office, so the
whole product can be rebuilt from GitHub.

```
server/
├── Dockerfile              builds ghcr.io/evalmandy-arch/hackabi-suite-backend
├── check.py                build-time sanity check (fails the image, not the site)
├── package.json / yarn.lock  frontend workspace (images, deps)
├── frontend/               the Home Office SPA source (brand, Converter, Forms, ...)
└── suite/                  the Python package that is copied over the base app
    ├── hooks.py            app metadata + website route rules
    ├── drive/api/*.py      Rooms, office previews, file endpoints
    ├── suite_core/api/     Forms backend (fields, PDF, public links)
    ├── suite_core/desk_admin.py  Admin console: accounts, app access, quotas, Drive quota
    ├── mail/api/connected.py     Connected accounts (Gmail/Yahoo/Outlook/generic IMAP+SMTP)
    ├── www/suite.py        the /suite page controller
    ├── www/suite.html      generated page shell (yarn build)
    └── public/frontend/    generated assets (yarn build)
```

The heavy, unmodified bench (Frappe 16, ERPNext 16, the upstream `suite` app,
Helpdesk, Telephony, Teams/Gameplan, Node, Chromium, OnlyOffice) lives in the
base image `ghcr.io/evalmandy-arch/hackabi-suite-base:v3`. Only our files are
layered on top, so an image build takes a couple of minutes instead of an hour.
The base recipe is `base-v3.Dockerfile` plus `gameplan_brand.py`.

## Rebuild and deploy

1. **Push to `main`.** The `Build container image` workflow builds the
   frontend, then the arm64 image, and publishes:

   ```
   ghcr.io/evalmandy-arch/hackabi-suite-backend:latest
   ghcr.io/evalmandy-arch/hackabi-suite-backend:sha-<commit>
   ```

2. **On the server** (`mandy1`):

   ```bash
   cd /root
   docker compose -f frappe-compose.yml pull backend frontend
   docker compose -f frappe-compose.yml up -d backend frontend
   docker exec frappe-backend-1 bench --site desk.hackabi.com clear-cache
   ```

   The image now contains the built SPA, so **both** the backend and the nginx
   frontend must be recreated (not just restarted) after a pull:

   ```bash
   docker compose -f frappe-compose.yml up -d --force-recreate backend frontend
   ```

   `restart` keeps the old container config and the old files; `--force-recreate`
   is what makes the new asset hashes line up with the new `index.html`.

4. **Two sites, one bench:**

   ```bash
   docker exec frappe-backend-1 bench --site desk.hackabi.com clear-cache
   docker exec frappe-backend-1 bench --site erp.hackabi.com clear-cache
   ```

   `desk.hackabi.com` serves Home Office only (frappe + suite);
   `erp.hackabi.com` serves ERPNext + Helpdesk.

## Desk admin and connected mail

Two suite-native additions, both ordinary pages on `desk.hackabi.com`:

### `/admin` - the account console

Visible to Desk Admins only (the `Desk Access` row with `is_admin`). From
here an admin can:

- see every desk account, its mailbox address and its live usage;
- create an account (the mailbox, mailbox quota, Drive quota and every app
  come with it);
- enable or disable an individual app per person - the record stores the
  **disabled** apps, so apps added later are on by default;
- change quotas: Drive space in MB (`Drive Settings.quota`, 0 = unlimited)
  and mailbox size in MB (Stalwart `maxDiskQuota`, translated to bytes);
- reset a password, promote or demote another admin, disable or delete an
  account (a deleted account takes its mailbox, Drive settings, access row
  and connected mail with it);
- see the deployment state of the two service-backed apps - **Duet** at
  `/duet` and **Sign** at `/sign` - and open them from the console. Both are
  pinned upstream services, listed in the apps dashboard and in every
  account's Apps switches like the suite-native apps. See
  `scripts/bench/README.md` for the install and the site-config keys.

`Administrator` is listed but cannot be edited or deleted, and the console
refuses to remove the last remaining admin, so nobody can lock the desk out.

A disabled app is hidden from that person everywhere, not merely greyed out:
the launcher, the Apps menu, the command palette shortcuts, the phone app
sheet, the onboarding welcome strip and the last-app restore all skip it, and
opening its URL directly bounces back to `/suite`. Closing an app never removes
data - it only takes the app away from the people it is closed for. A screen
already open keeps working until the next navigation.

### `/mail/connected` - other mailboxes

Gmail, Yahoo Mail, Outlook/Microsoft 365 and any IMAP/SMTP webmail or custom
host can be attached to the signed-in desk account. The page is in the Mail
sidebar above the folders. Provider presets fill in the host names; the help
text says where to get an app password.

- Passwords and OAuth2 refresh tokens are stored in encrypted `Password`
  fields in `Connected Mail Account`.
- Message headers are synced into `Connected Message` every five minutes (and
  on demand with **Sync**); bodies are fetched from the provider when opened,
  never copied.
- Sending uses the provider's own SMTP from the provider's own address, and a
  copy is filed in that account's Sent folder.
- Gmail and Yahoo need an app password with 2-step verification on. Outlook
  has retired password auth for IMAP/SMTP: those accounts need an OAuth2
  refresh token from a registered Microsoft app (the fields are in the
  dialog).

Both modules create their DocTypes on first use (`ensure_schema()` from
`after_migrate`), so a fresh site needs no manual DocType setup.

## Unified Office (separate site)

`server/unified_office` is the integration package from the Unified Office
starter zip. Two things live there, and they are not the same product:

- `docs/`, `upstreams/` and `scripts/` are the **authoritative plan**: the
  source audit, the exact upstream commit pins and the extraction rules. The
  production target is our `server/suite` fork — new apps go into
  `frontend/src/apps/registry.ts` and `frontend/src/router/index.ts`, and the
  editors mount inside the existing Writer/Sheets/Drive routes.
- The small Frappe app + `/unified-office` shell is deployed on its **own
  site** (`office.hackabi.com`) as an isolated **prototype lab**, so the
  document API, permissions and editor adapters can be exercised on a real
  bench without touching `desk.hackabi.com`. It is not the product; product
  features do not go there.

- It is installed by a `.pth` file in `server/Dockerfile` (the bench runs Python
  3.14 without `setuptools`, so `pip install -e` cannot work), and its assets
  are served from `/assets/unified_office/frontend/`. `apps/` is inside the
  image and `sites/` is the only volume, so the app must ship in the image;
  dropping files into a running container is lost on the next deploy.
- CI builds its SPA in the same job as the Suite SPA (see
  `.github/workflows/container.yml`).
- The site itself is created once, on the server:

  ```bash
  docker exec frappe-backend-1 bash -lc \
    "cd /home/frappe/frappe-bench && bench new-site office.hackabi.com \
       --db-root-password <root> --admin-password '<password>' --no-mariadb-socket"
  docker exec frappe-backend-1 bash -lc \
    "cd /home/frappe/frappe-bench && bench --site office.hackabi.com install-app unified_office"
  ```

- Routing is the shared `frontend` service: the host is added to the
  `frontend-http` Traefik rule, and DNS needs an `A office -> 152.67.138.246`
  record before the certificate can be issued.

What the starter does **not** do (by design, documented in its `docs/`): DOCX
and XLSX import/export, offline copies, collaboration, and any real PDF
signing. `Office Document` stores editor JSON for the Umo/Univer demos; it is
not a Drive replacement and not the production content store.

## Local build (optional)

```bash
cd server
yarn install --frozen-lockfile
yarn build
```

Then run the image locally or copy the output into a bench at
`apps/suite/suite/`.

## Notes

- `suite/www/office.html` is hand-written (the `/office` preview page).
  `suite.html` and `service-worker.js` are build output.
- PWA icons and splash screens are generated from the logo artwork in
  `frontend/src/assets/brand/` (see `FRAPPE-NOTES.md` on the server for the
  generator script).
- Brand colours and fonts live in `frontend/src/index.css` and
  `frontend/src/assets/fonts/`.
