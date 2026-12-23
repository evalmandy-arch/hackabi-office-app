# opendoc-share — the single Suite collaboration engine

`app.mjs` is the HTTP/auth/storage half of the CasualOffice collaboration relay.
It is kept here so the deployment is reproducible; the running copy on the
server lives in `/tmp/opendoc-share/` and is built with `Dockerfile` in that
directory. `opendoc-relay` is the pinned native binary from the OpenDoc pin.

## What this service owns

- WebSocket rooms for all three WASM editors: `/collab/rooms/<id>` (Writer),
  `/collab?room=<key>` (Present), `/collab?doc=<key>` (Sheets).
- Frappe-authenticated grants. The relay never sees a user cookie.
- Snapshots, revisions, version history and share links on `/var/lib/opendoc-rooms`.

## Durability

`atomic.mjs` provides `atomicWrite`: temp file → `fsync` → rename → directory
`fsync`. All snapshot, version, revision, seed and key writes use it, so a
crash cannot truncate a stored JSON document. `atomic.test.mjs` covers it with
`node --test`.

Backups: `/var/lib/opendoc-rooms` is a bind-mounted host directory. Back it up
with `scripts/backup-collab.sh` (installed as a daily cron job on the server).

## Do not replace with Hocuspocus/Yjs

The engines do not speak Yjs. Their CRDT frames are produced in WASM; Hocuspocus
accepts only Yjs updates. See `docs/COLLABORATION-ENGINE.md` for the decision and
the spike gate.
