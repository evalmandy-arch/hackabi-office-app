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
