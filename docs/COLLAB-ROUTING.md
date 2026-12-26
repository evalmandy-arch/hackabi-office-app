# /collab routing contract (T0.4)

Defined now; the Traefik implementation waits for T2.2.

## Request path

- The collaboration relay is reached at `https://<tenant-domain>/collab` (the
  prefix is `COLLAB_PREFIX`, default `/collab`). It is the only public entry;
  the relay itself listens on a private port.
- HTTP endpoints under the prefix:
  - `POST /collab/api/shares?file=<id>` create/seed a room
  - `GET|POST /collab/api/shares/<id>/snapshot`
  - `GET|POST /collab/api/shares/<id>/versions[/<version>]`
  - `GET /collab/api/shares/<id>/identity`
  - `POST /collab/rooms/<room>/grant` - cookie-authenticated; the suite signs it
- WebSocket upgrade: `wss://<tenant-domain>/collab/rooms/<room>?grant=<JWT>`

## Tenant resolution

The relay never trusts the `Host` header for identity. It is configured with
`TENANT_ID`, `SITE_URL` and `SITE_NAME`, and resolves the tenant of every
collaboration request from the **signed grant**:

- `tid` must equal the instance's `TENANT_ID`;
- `iss`-style pinning is not used; the key is resolved by `(tid, kid)`;
- the grant's `doc` must be the room's document;
- `mode` is enforced before the connection is accepted.

## Headers the edge must set

- `X-Frappe-Site-Name: <SITE_NAME>` on requests the relay forwards to Frappe
  (the relay sets it from its own config, overwriting any client value).
- Forward `Host`, `X-Forwarded-Host`, `X-Forwarded-Proto`, `X-Forwarded-For`;
  the relay trusts no client-supplied identity header.
- WebSocket upgrades keep `Connection: Upgrade`, `Upgrade: websocket`,
  `Sec-WebSocket-Key`, `Sec-WebSocket-Version` and `Sec-WebSocket-Protocol`.

## Logging

The grant is a bearer credential and must never reach a log:

- The Node relay redacts it (`share/lib/redact.mjs`) from its own errors and
  from the relay child's stdout/stderr before writing.
- Traefik's access log must not record the query string for this route. When
  the route is implemented in T2.2, drop the query field from the access log
  (or exclude this router from access logging) and verify the exact Traefik v3
  field name against the running version - a grant in an access log is a leaked
  credential.

## Storage and sessions

- Room ids are `<tid>:<doctype>:<name>`; snapshots and revisions live under
  `tenants/<tid>/collab/<doctype>/<name>` on the relay volume.
- A connection that has not presented a fresh grant within
  `COLLAB_SESSION_WINDOW_SECONDS` (default 900) is closed; the client requests a
  new grant and reconnects before that.

## Deferred

The Traefik router (`PathPrefix(/collab)` on each tenant domain to that tenant's
relay) is implemented in T2.2 together with the full routing contract.
