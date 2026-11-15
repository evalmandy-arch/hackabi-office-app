# OpenDoc host-I/O bridge (patch for pinned `opendoc`)

**Pinned commit:** `5ac261ceadbb0fa0bcbe729ce3c2e20721756949`
**Patch:** `0001-host-io-contract.patch` — `git apply`-clean against that pin.

## Why this exists

OpenDoc ships an embed whose contract (contract v1) has **no document I/O**: the
visitor's file picker in, a browser download out. The Suite's storage is
authoritative, so the editor is useless for Drive documents until it can hand
bytes back and forth. The product charter rules out track-and-wait, so the
bridge is built into the engine as a small, upstream-shaped patch.

## What it adds

| Surface | Change |
|---|---|
| `webapp/src/capabilities.mjs` | `hostConfig()` reads `?hostIo=1` → `hostIo` |
| `webapp/src/host_contract.mjs` | contract table: `host.io.open` (`requires: open`), `host.io.export` (`requires: save`). One new event `export-bytes` carrying `{intent, format, name, mime, bytes, report}`. |
| `webapp/src/host_session.mjs` | new `noteWriteBytes(intent, detail)` → emits `export-bytes`; registry commands may return `{ value }` and the `execute` result carries it |
| `webapp/src/editor_save.mjs` | new `exportDocumentBytesForHost(intent)` — exact/preserve fallback, bytes copied out of the wasm buffer before `artifact.free()`; Save's write path branches to host bytes when `?hostIo=1` (`markDocumentSaved` still runs) |
| `webapp/src/editor_palette.mjs` | two `hostOnly` rows (`host.io.open`, `host.io.export`), never in the palette; the registry is per-surface: `host` surface keeps them, everyone else does not |
| `webapp/src/main.js` | the session registry uses `surface: "host"` |

All additive on top of contract v1: no existing command's requirement changes,
no event field is removed, so a `postMessage` or `window.opendoc` caller behaves
as upstream until it opts in (`?hostIo=1` for byte-save routing; always for
`host.io.*` commands, which upstream declares no knowledge of).

`CONTRACT_VERSION` stays `1` — additive commands, additive event.

## Why it looks like this

Bytes run through the places the engine already uses — `ed.doc.exportAs` and
the open path — so the compatibility report, the draft bookkeeping and the
undo stack all behave as upstream intends. `host.io.export` is a command like
every other command, gated by the `save` capability through the same gate;
the bytes leave on the `execute` result's `value`, so the response is one
round trip and correlates like everything else.

## What the Suite does with it

`server/suite/frontend/src/apps/writer/pages/OpenDocDocument.vue` opens
`editor.html?mode=edit&chrome=-brand&hostIo=1&hostOrigin=<origin>` in a
same-origin sandboxed iframe (`allow-scripts allow-same-origin` only — no
downloads, no modals, no popups), waits for `ready`, then calls
`execute('host.io.open', [bytes, fileName])`. Save — by Suite's header button or
the editor's own save path (`?hostIo=1`) — returns bytes; the Suite POSTs them
to `suite.drive.api.unified.save_docx` with the SHA-256 expected hash, which is
the optimistic concurrency check from the Casual slice, unchanged.

## How to regenerate this patch

```bash
git clone --depth 1 https://github.com/CasualOffice/opendoc.git /tmp/opendoc
cd /tmp/opendoc
# make edits
git diff > 0001-host-io-contract.patch
```

Keep the sequence above; the build script applies it on top of the pin and
fails loudly if it does not apply cleanly.
