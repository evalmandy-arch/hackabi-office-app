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

## Binary/source search (2026-12-26, one-hour time-box)

Result: **neither the `opendoc-relay` binary nor its source is available** in
any accessible repository, GHCR package, or PC path. The contract above therefore
remains inferred from the spawn code, not measured against the real binary.

1. OpenDoc bundle build: `CasualOffice/opendoc @
   5ac261ceadbb0fa0bcbe729ce3c2e20721756949` (Apache-2.0) + 37 patches in
   `server/unified_office/patches/opendoc/*.patch`, built by
   `scripts/build-opendoc.sh` with `wasm-pack`. Docs state `opendoc-relay` is
   built from the same checkout and bundled in `opendoc-share:v1`.
2. `gh repo list evalmandy-arch`: `hackabi-office-app`, `opencalendar`,
   `hermes-agent` — no OpenDoc fork.
3. CI arm64 search: `hackabi-office-backend` (digest of
   `:sha-3aff91d0c3a35ce2e84705ed2e726322ad0e2343`) contains
   `services/opendoc-share/{app.mjs,Dockerfile}` only (Dockerfile has
   `COPY opendoc-relay /usr/local/bin/opendoc-relay`). GHCR packages:
   `hackabi-suite-backend`, `hackabi-suite-sfu`, `hackabi-suite-collab`,
   `hackabi-suite-base`, `hackabi-office-backend` — no `opendoc-share`.
   `hackabi-suite-collab:latest`
   (`sha256:c56cb67aee0af8eef5f30e1763b66eaabc2bfb406c6cc02e18e591be94bf23f8`)
   has no relay/opendoc paths; `hackabi-suite-backend:latest`
   (`sha256:5ce6f2dd3b83d8244b8f6a182c4135c676e5698b121f74cb291c5a512f1b66ae`)
   has only `E2EEEpochRelay.ts` (TypeScript, SHA-256
   `ee68f239e4db4a5791ddfc7156f3c1447296e43560c1c7365e820e19efffc529`),
   not the relay ELF.
4. PC search: no `Cargo.toml` naming a relay under Windows or WSL user paths;
   Docker Desktop image cache holds only `ho-standin-base:ci` with no
   opendoc/relay files.

Needed to finish the relay gate: the `opendoc-share:v1` image or `opendoc-relay`
arm64 binary pinned by digest + SHA-256, **or** the pinned
`CasualOffice/opendoc @ 5ac261ceadbb0fa0bcbe729ce3c2e20721756949` source
(including the relay crate and all modifications/patches) so CI can build it
with every modification applied and prove equivalence. Until then the real
two-client scenario, granted-mode contract measurement and `v0.1.0` tag remain
blocked.
