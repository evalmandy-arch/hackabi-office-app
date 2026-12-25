# COLLAB-BINARY-CONTRACT.md

Status: **UNVERIFIED — relay binary and relay source not available** (2026-12-26, one-hour search complete).

No facts about the relay's wire contract, grant verification, persistence layout or
licence could be measured because neither the `opendoc-relay` binary nor its
source was found in any accessible location. No real two-client scenario was run.

## Search record (in order)

1. **Engine build provenance**: `server/unified_office/scripts/build-opendoc.sh`
   builds OpenDoc from pinned `CasualOffice/opendoc @
   5ac261ceadbb0fa0bcbe729ce3c2e20721756949` (Apache-2.0) plus 37 host patches
   in `server/unified_office/patches/opendoc/*.patch`, via `wasm-pack`, adding
   `share-provider.js` and `suite-host.js` and writing `build-info.txt`.
   `server/unified_office/docs/OPENDOC-PIVOT.md` states that the relay is the
   pinned `opendoc-relay` binary built from the same checkout and bundled in the
   `opendoc-share:v1` image; `services/opendoc-share/Dockerfile` has
   `COPY opendoc-relay /usr/local/bin/opendoc-relay`.
2. **`gh repo list evalmandy-arch`**: 3 repositories — `hackabi-office-app`,
   `opencalendar`, `hermes-agent`. **No OpenDoc fork.**
3. **CI arm64 image search** (`relay-search-arm64`, `relay-binary-collab`):
   - `ghcr.io/evalmandy-arch/hackabi-office-backend` (digest of
     `:sha-3aff91d0c3a35ce2e84705ed2e726322ad0e2343`): contains
     `apps/unified_office/services/opendoc-share/{app.mjs,Dockerfile}` only;
     no relay binary.
   - GHCR packages for `evalmandy-arch`: `hackabi-suite-backend`,
     `hackabi-suite-sfu`, `hackabi-suite-collab`, `hackabi-suite-base`,
     `hackabi-office-backend`. **No `opendoc-share` package.**
   - `ghcr.io/evalmandy-arch/hackabi-suite-collab:latest`
     (`sha256:c56cb67aee0af8eef5f30e1763b66eaabc2bfb406c6cc02e18e591be94bf23f8`):
     no `relay`/`opendoc` paths.
   - `ghcr.io/evalmandy-arch/hackabi-suite-backend:latest`
     (`sha256:5ce6f2dd3b83d8244b8f6a182c4135c676e5698b121f74cb291c5a512f1b66ae`):
     only `E2EEEpochRelay.ts` (TypeScript, SHA-256
     `ee68f239e4db4a5791ddfc7156f3c1447296e43560c1c7365e820e19efffc529`);
     not an `opendoc-relay` ELF binary.
4. **Owner's PC**: no `Cargo.toml` naming a relay under
   `C:\Users\DELL\{Projects,Desktop,Downloads,Documents}` or WSL `/home/dell`;
   Docker Desktop image cache holds only `ho-standin-base:ci` with no
   opendoc/relay files.

## What is needed to complete the relay gate

Either:
- the `opendoc-share:v1` image or the `opendoc-relay` arm64 binary, pinned by
  image digest and file SHA-256; or
- the pinned `CasualOffice/opendoc @ 5ac261ceadbb0fa0bcbe729ce3c2e20721756949`
  source (including the relay crate and all modifications/patches), so it can be
  built in CI with every modification applied and proven equivalent.

Until one of those is supplied, the real two-client scenario (binary frames,
`tenants/<tid>/collab/` persistence, tenant B refused, read grant cannot write,
session guard on live path) and the granted-mode contract measurement remain
blocked, and `v0.1.0` must not be tagged on the relay gate.
