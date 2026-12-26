# COLLAB-BINARY-CONTRACT.md

Measured against `opendoc-relay` built in CI on `ubuntu-24.04-arm` from the
pinned public source plus the repository's patch series (no unmodified upstream
build, no image-only modifications). CI job: `relay-build-scenario`, green on
`dfa3dc3` (run `51836324899`).

## Source of truth and exact build recipe

- Upstream: `https://github.com/CasualOffice/opendoc.git` @
  `5ac261ceadbb0fa0bcbe729ce3c2e20721756949` (Apache-2.0; `LICENSE` and
  `NOTICE` preserved in the artifact).
- Modifications: all 37 patches in `server/unified_office/patches/opendoc/*.patch`
  applied in lexical order with `git apply --check` + `git apply`;
  **patch_failures=0**. The patch series is the source of truth for OpenDoc and
  every other engine; no engine is ever replaced by an unmodified upstream build.
- Relay crate: `server/Cargo.toml`, package/binary `opendoc-relay`.
  **Granted mode is supported**: `server/src/main.rs` dispatches
  `serve <journal> <addr> granted <ed25519-public-key-base64url> <audience>` to
  `Access::Granted(Box::new(JwtVerifier))`.
- Build recipe (native aarch64):
  ```
  rustup toolchain install 1.96.0 --profile minimal
  git clone https://github.com/CasualOffice/opendoc.git && checkout 5ac261ceadbb0fa0bcbe729ce3c2e20721756949
  for p in server/unified_office/patches/opendoc/*.patch; do git apply --check "$p" && git apply "$p"; done
  cargo build --locked --release --package opendoc-relay --bin opendoc-relay
  ```
- Binary artifact `opendoc-relay-arm64` (3,937,000 bytes), SHA-256:
  **`f06ed35d06f320451fac78481fabc4007f2cb722e7c0d9f186d2eae1ef728e25`**.
- Published `opendoc-share` image (CI stage: `server/unified_office/share/app.mjs`
  + `Dockerfile` + the patched relay binary), pinned by digest:
  **`ghcr.io/evalmandy-arch/opendoc-share@sha256:7cce2927ae5f1ae6d62e2968a3fc5c9fa591d8f7d6f06cdbfedd2c54124fc045`**
  (tag `sha-843b0e29be0569064122dd6abe0a17a1b92c38a5`).

## Measured protocol contract (replaces the previous inferred contract)

- Transport: RFC 6455 WebSocket carrying `ODC1` binary frames
  (`FRAME_MAGIC="ODC1"`, frame version 1 little-endian u16, payload encoding 1
  = JSON little-endian u16, payload length u32 little-endian, then JSON).
  Protocol version 7 (`PROTOCOL_VERSION`).
- Client messages: `{"Join": {protocol, identity, grant, resume}}` and
  `{"Submit": {client, seq, base, operations}}`; `Base` is `{"Revision": u64}`
  or `"Chained"`; `operations` must be non-empty valid `WireOperation`s
  (32-lowercase-hex node IDs).
- Server messages observed: `Welcome`, `Ack`, `Apply` (with `Arrival` including
  `author`), `ParticipantJoined`, `Refused`, `Stopped`.
- `serve ... granted <key> <audience>`:
  - Key is 32 raw Ed25519 public-key bytes, unpadded base64url.
  - Grant JWT: header `{"alg":"EdDSA","typ":"JWT"}`; any other `alg` (including
    `none`) refused. Signature is Ed25519 over `header.payload`, verified with
    `verify_strict`.
  - Claims required by measurement: `sub` (must equal `Join.identity`),
    `aud` (single string equal to the configured audience), `exp` (seconds),
    `role` (`editor` | `viewer` | ...). `nbf` enforced when present.
  - Measured refusals: wrong audience, expired token, future `nbf`, wrong
    signing key, `alg=none`, subject mismatch, grantless join, and **audience
    array** all return `Stopped { reason: "NotAuthorised" }`. A string `aud`
    equal to the room audience is accepted. (Clock leeway is 60 s in source.)
  - `role=viewer` joins with all capabilities false and receives
    `Refused { reason: "ReadOnlyAccess" }` on Submit.
- Session guard on the live path: Submit with a forged `client` id and Submit
  before Join both return `Refused { reason: "NotAuthorised" }`.
- Persistence: journal path `tenants/<tid>/collab/<room>.journal`; after two
  ordered chunks `opendoc-relay inspect` reported
  `replayed 2 ordered chunks | ordered entries retained: 2` (1619 bytes).

## Two-client scenario results (19 checks, all PASS)

- Two granted clients (`alice`, `bob`) received `Welcome` with distinct
  server-assigned `ClientId` 0 and 1; binary `InsertText` frames from A were
  ordered (`Ack revision 1`) and fanned out to B (`Apply` with attested
  author `alice`), and vice versa (`Ack revision 2`).
- Read grant cannot write, forged client id and pre-join Submit refused.
- Tenant B (different key and audience) refused on tenant A's relay.
- Grant contract measured with test tokens as listed above.

## Issuer -> real relay chain test (3 checks, all PASS)

`scripts/ci/relay_grant_chain.py` calls the actual
`ho_tenant.collab.issue_grant("File", "doc-1", "write"|"read")` with real Ed25519
keys, then starts the real binary in granted mode using the derived raw
public key and the grant's `aud`. Result: the write grant was accepted
(`Welcome` with edit capability) and ordered a binary frame (`Ack revision 1`);
the read grant was accepted for joining but refused on write
(`Refused ReadOnlyAccess`).

## Upstream licence

Apache-2.0 (`LICENSE`, `NOTICE` included in the `opendoc-relay-arm64` artifact).
