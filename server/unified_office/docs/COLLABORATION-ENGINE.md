# Collaboration engine decision

**One engine: `opendoc-share`.** Hocuspocus v4/Yjs was removed with the native
editors. The three WASM editors do not speak Yjs; their CRDT frames are produced
inside WASM and the relay orders those frames. See `share/README.md`.

## Why not Hocuspocus + Yjs

- No `yjs` or `hocuspocus` code exists in any deployed engine bundle.
- OpenDoc's transport contract calls `collabJoinFrame`, `collabNextChunk`,
  `collabReceiveFrame` and `collabLeaveFrame`; these are Casual CRDT operations.
- The relay understands framing metadata — server-assigned `ClientId`, ordered
  `Revision`, `(client, seq)` idempotency — but not document semantics.
- Replacing it would require forking three pinned engines, a second CRDT bridge,
  a migration of 9 live rooms and reimplementation of share/snapshot/version
  semantics. Hocuspocus v2 and v4 are wire-incompatible.

## Hardening instead

- `share/atomic.mjs` makes every state write crash-atomic.
- `scripts/backup-collab.sh` backs up the room volume daily (7-day retention).
- `/healthz` on the relay reports `{ ok, rooms }`.
- Duplicate/out-of-order/stale handling is specified in the Casual protocol
  (`crates/casual-doc-transaction/src/protocol.rs`) and the client transport
  (`src/collab_transport.mjs` in the pinned engine).

## Revisit only if

A new editor requires Tiptap/Yjs interoperability. Then run the spike: first
prove a Yjs adapter can satisfy `setTransport`'s contract and deliver remote
changes through the engine's own write path; if it cannot, stop.
