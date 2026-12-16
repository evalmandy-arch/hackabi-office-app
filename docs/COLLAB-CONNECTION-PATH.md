# Collaboration connection path (T0.4)

Who does what, from browser to relay, in order.

## 1. Browser

- The editor page (`opendoc/editor.html` and the other engines) runs the WASM engine.
- The host provider `server/unified_office/share/share-provider.js` supplies
  `globalThis.OPENDOC_COLLABORATION`. Its `credentialsFor(payload)` calls
  `POST /collab/rooms/<id>/grant` with the user's cookie and CSRF token, and
  returns `{ grant }`. It never caches: every call gets a fresh grant.
- The engine opens the WebSocket to `/collab/rooms/<id>?grant=<JWT>` (link-edit
  rooms for Sheets/Slides use `/collab?room=<key>` / `?doc=<key>` instead).

## 2. Traefik

- Router on `Host(<tenant domain>) && PathPrefix(/collab)`, priority 490,
  TLS via the tenant certificate resolver.
- Middleware `stripPrefix /collab`, service port 8100
  (`scripts/bench/recreate-opendoc-share.sh`).
- The implementation of this route for arbitrary tenant domains is T2.2; the
  contract is in `docs/COLLAB-ROUTING.md`.

## 3. Which process takes the WebSocket upgrade

`node /opt/opendoc-share/app.mjs` - the Node service in this repository
(`share/app.mjs`), listening on 8100. Its `server.on("upgrade")` handler
(`handleUpgrade`) decides, authenticates and only then pipes the socket to the
per-room child process `opendoc-relay` (spawned per room). The Node process, not
the relay binary, takes the browser's upgrade.

## 4. Where the grant is presented

- Minted at `POST /collab/rooms/<id>/grant` (HTTP, cookie-authenticated).
- Presented on the WebSocket upgrade URL as `?grant=<JWT>`.

## 5. Which code verifies it

Two layers:

1. **Node service**: `verifyRoomGrant()` in `share/app.mjs` calls
   `verifyGrant()` in `share/lib/grant.mjs` with the tenant's `KeyResolver`
   (`share/lib/keys.mjs`). It pins `alg` to EdDSA, caps the lifetime, checks
   `tid` against the instance, enforces `mode`, and checks single-use `jti`.
2. **opendoc-relay binary**: yes, it verifies tokens itself. In `granted` mode
   the Node service spawns it with the public key and the room audience
   (`opendoc-relay serve <journal> <addr> granted <publicKey> <audience>`), and
   the binary validates the grant and requires the join identity to equal the
   grant subject (its `Access::Granted`, `server/src/access.rs`, as referenced by
   `share-provider.js`). The binary is pinned and not modified here.

The Node layer is the tenant gate (tenant, issuer, lifetime, mode, replay); the
binary is the room-level gate (signature, audience, subject). Both must accept
before frames flow.
