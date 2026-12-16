# What the relay binary receives (T0.4)

From the spawn code (`server/unified_office/share/app.mjs`, `ensureRelay`) and
the comments in `share/share-provider.js`; the binary itself is pinned and not
in this repository.

## Arguments

```
opendoc-relay serve <journal-path> 127.0.0.1:<free-port> granted <publicKeyB64Url> <audience>
```
- `journal-path`: the room's journal file.
- address: loopback, a free port picked by the Node layer.
- policy: `granted` (or `editor` for link-edit rooms).
- `publicKeyB64Url`: the Ed25519 public key as **raw 32-byte x, base64url, no
  padding** (exported from the JWK).
- `audience`: `${PUBLIC_BASE}${COLLAB_PREFIX}/rooms/${roomId}`.

## Environment

`spawn(bin, args, { stdio: [...] })` - the child inherits the Node process's
environment unfiltered. Anything in the relay container's env is visible to the
binary (a risk to tighten when the binary is source-available).

## Token

The grant is **not** passed to the binary as an argument or env var. The client
presents it on the WebSocket connection (the Node layer reads `?grant=`), and the
binary validates it during the handshake. The Node layer only tells the binary
which public key and audience to expect.

## What the binary requires in `granted` mode (inferred)

From the previous minting code `grantFor()` - the code the binary accepted
before this task - a grant carries:

| Claim | Meaning |
| --- | --- |
| `sub` | user id; the join identity must equal it (`Access::Granted`) |
| `name` | display name |
| `aud` | the room audience above |
| `exp` | expiry (seconds) |
| `role` | authority, `editor`/`viewer` |

Algorithm: **EdDSA (Ed25519)**, header `{"alg":"EdDSA","typ":"JWT"}`. Key
format: raw Ed25519 public key, base64url.

## What `ho_tenant.collab.issue_grant` now produces

`tid`, `site`, `sub`, `name`, `doc`, `mode`, `role` (`editor` for write,
`viewer` for read), `aud` (same room expression), `jti`, `iat`, `exp` (90 s),
`kid`; header `alg=EdDSA`, `kid`. `public_keys_raw()` exposes the raw key the
binary needs (the relay's own `KeyResolver` uses the SPKI form).

## Cannot be determined without the binary/source

- Exact claim validation (does it require `role`? ignore unknown claims? check `aud` exactly?).
- How the token is transported (query, subprotocol or first frame) and whether `tid`/`mode` are understood at all.
- Clock-skew allowance and replay handling inside the binary.
- Whether the binary performs its own Frappe call or trusts the Node layer's identity.

Until the owner supplies the source or the binary with its checksum, the
protocol-level two-client scenario stays blocked.
