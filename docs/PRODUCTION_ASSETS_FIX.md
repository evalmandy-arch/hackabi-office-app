# Production assets fix (CSS 404s)

Status: diagnosis + plan. Nothing on the running VPS was changed for this,
beyond the earlier attempts described below.

## Root cause

The suite runs as several containers from one image:

- `office-backend` (gunicorn) renders pages and reads the asset manifest.
- `office-frontend` (nginx) serves `/assets/...` **from its own container
  filesystem**: `location /assets { try_files $uri =404; }` with the bench
  directory as root.

After the Frappe 16.53 → 16.64 migration, `bench build` was run in the
**backend** container. That wrote new hashed bundles and a new manifest into the
backend container's writable layer. The frontend container still had the image's
original bundles, so the page referenced files (for example
`login.bundle.UMVMY3QW.css`) that exist in the backend but not in the
frontend - every Frappe CSS/JS bundle returned 404 while the suite's own CSS
(served from the sites volume) returned 200.

`docker compose restart office-backend` does not help: a container restart
throws away the runtime build, and the entrypoint re-links `sites/assets` to the
image's assets. A runtime `bench build` is never shared between containers and
never survives a restart.

## Smallest reversible interim fix (owner approval needed)

Copy the built assets from the backend container into the frontend container
and reload nginx - no image build, no file on the host changed:

```bash
docker cp home-office-office-backend-1:/home/frappe/frappe-bench/assets/. /tmp/assets
docker cp /tmp/assets home-office-office-frontend-1:/home/frappe/frappe-bench/assets
docker exec home-office-office-frontend-1 nginx -s reload
```

Rollback: `docker compose up -d --force-recreate office-frontend` restores the
image's assets. This is a stop-gap: it is lost on the next frontend recreate.

## Durable fix (built in CI, deployed by digest after a backup)

1. `server/Dockerfile` runs `bench build` before `check.py`, so the image's
   assets and manifest are produced together and every container of that image
   has identical files. (The change is written on the T0.6 branch; it has not
   been built since builds were moved off the VPS.)
2. CI builds and pushes the image (release-verify / the release workflow) and
   records the digest.
3. Before deploying: database dump and sites-volume backup:
   `mariadb-dump --all-databases` and `tar` of the `home-office_suite_sites`
   volume.
4. Deploy by digest: set `HO_IMAGE=ghcr.io/...@sha256:<digest>` in
   `/opt/home-office/.env`, then `docker compose up -d --force-recreate`.
5. Verify: login page CSS/JS bundles return 200, `bench version` matches the
   pin, login and `ping` work.

## Rollback

- Redeploy the previous digest (`HO_IMAGE` back, force-recreate).
- If the database was migrated, restore the dump taken in step 3
  (`pre-16.64.sql` and `pre-16.64-final.sql` already exist on the host) and
  re-create the containers on the old digest.

## Where `sites/assets` lives, per container

Every office service mounts the same named volume
`home-office_suite_sites` at `/home/frappe/frappe-bench/sites`
(`docker inspect ... --format '{{range .Mounts}}...'`). Inside it,
`sites/assets` is a **symlink** created by the container entrypoint
("Linking fresh assets to volume...") that points at
`/home/frappe/frappe-bench/assets`.

That target is **not a volume** - it lives in each container's own filesystem:

| Container | What `/home/frappe/frappe-bench/assets` holds |
| --- | --- |
| `office-backend` | the image's assets plus any runtime `bench build` output (writable layer, lost on restart) |
| `office-frontend` | the image's assets only (it never builds) |
| queues, scheduler, websocket | the image's assets (unused for serving) |

So the sites volume stores only the symlink and the site data; the bundles
themselves are per container, which is exactly why a backend-only rebuild is
invisible to the frontend.

## Verification steps

```bash
# 1. The page references a bundle:
curl -s https://desk.hackabi.com/login | grep -oE 'href="[^"]+\.css[^"]*"' | head
# 2. Is it served?
curl -s -o /dev/null -w '%{http_code}\n' https://desk.hackabi.com/assets/frappe/dist/css/<bundle>.css
# 3. Does each container have it?
for c in office-backend office-frontend; do
  docker exec home-office-$c-1 ls /home/frappe/frappe-bench/assets/frappe/dist/css | grep <bundle> || echo "missing in $c"
done
# 4. Reinspect the mounts / symlink
docker inspect home-office-office-frontend-1 --format '{{range .Mounts}}{{.Type}} {{.Destination}}{{"\n"}}{{end}}'
docker exec home-office-office-frontend-1 ls -la /home/frappe/frappe-bench/sites/assets
```

Expected after a correct deploy: step 2 returns 200 and step 3 finds the same
file in both containers.

## Caveat on the interim fix

The interim fix copies files into the **frontend container's writable layer**.
It is lost as soon as that container is recreated (`docker compose up -d
--force-recreate office-frontend`, an image change, or a host reboot with
`--force-recreate` policies). It must not be mistaken for a durable fix; the
durable fix is the image build described above.

## Verification evidence

- 404s observed for `login.bundle.*.css`, `website.bundle.*.css`,
  `frappe-web.bundle.*.js`; the suite CSS 200.
- The same bundles exist in the backend container after `bench build`.
- The frontend container's `sites/assets` is a symlink to its own
  `/home/frappe/frappe-bench/assets`, re-created by the entrypoint on start.
