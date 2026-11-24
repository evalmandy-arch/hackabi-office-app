# `hosts/` — the Suite side of each office engine

One directory per engine. These files are copied into the engine's built tree by
`scripts/build-<engine>.sh` and are the only code that connects a CasualOffice
engine to Suite. No upstream source is edited for the host contract: OpenDoc
ships its seam as `patches/opendoc/0001-host-io-contract.patch`, and OpenCalc's
host contract needs none. One correctness patch does exist for OpenCalc —
`patches/opencalc/0001-core-properties-namespace.patch`, for a package
openpyxl can produce but strict parsers refuse — and it is tracked separately
from the host bridge.

| Engine | File it becomes | How Suite drives it |
|---|---|---|
| `opencalc/editor.html` + `editor-host.js` | the frame page, at `/assets/suite/unified/xlsx/<build>/editor.html?mode=wopi` | OpenCalc's own page (header, ribbon, status bar, presence rail, AI dock). `editor-host.js` implements the same contract over `window.opencalcEditor` (`openBytesAsync`, `wasmApi().session_save`, `setReadOnly`, `markSaved`), and the `wopi` preset withdraws the engine's file commands. This is the arrangement the Sheets route uses. With `?landing=1` the same bridge opens the engine's own File page and draws Drive's workbooks into it — the entry surface Writer and Present already use. |
| `opencalc/suite.html` + `suite-host.js` | the frame page, at `/assets/suite/unified/xlsx/<build>/suite.html` | The element arrangement: OpenCalc ships `<opencalc-sheet>` with a real API (`open`, `save`, `on`, `configure`, `chrome`, `commands`), and the host page mounts it and translates for its parent. Kept as the fallback and as the build's proof that the element contract still holds. |
| `openpresent/suite-host.js` | a script injected into OpenPresent's own `editor.html` | OpenPresent has the seam its desktop shell uses: `window.__openpresentNative.open/save` and `globalThis.openpresentEditor`. The injected script implements those two hooks over `postMessage`. |

The three editors share one header sequence: a borderless Quick Access Save at
the left of the document name (with Undo/Redo beside it where the engine has
them), and an accent Share pill at the far right. Settings is not a second door
in the header: on Sheets the header gear is removed by
`patches/opencalc/0003-options-no-gear.patch`, and on every engine the File
page destination is labelled **Options**, as in Present.

OpenDoc is the third engine and the exception: it has no such seam, so it ships
`patches/opendoc/0001-host-io-contract.patch` instead, and its host is
`frontend/src/apps/writer/pages/OpenDocDocument.vue`. `0006-suite-chrome.patch`
brings its editor chrome into line with the other two: a 44px title row with
Save and Share at the right, a 34px tab strip carrying PDF and Help as tabs,
an 80px band with hidden group captions, and a File backstage in the same
shape. OpenDoc keeps its own accent; only the geometry and design style are
shared.

## The contract

Same origin, both directions, `suite: 'suiteOffice'` as the tag. The parent side
is `frontend/src/utils/officeEngine.ts`; every message is ignored unless
`event.source` is the frame and `event.origin` is this origin.

| Parent → frame | Meaning |
|---|---|
| `open` (`bytes`, `name`) | Replace the engine's document with these bytes, as this name. |
| `save` | Produce the document's bytes and send them back. |
| `access` (`access: 'edit' \| 'view'`) | What this visitor may do. `view` must refuse writes in the engine too, not only by hiding a button. |
| `saved` (`ok`) | The host wrote — or failed to write — the bytes to Drive. Dirty state changes only here. |
| `command` (`id`) | Run one of the engine's own commands (the slide show). |

| Frame → parent | Meaning |
|---|---|
| `ready` | The engine is up and can take a document. |
| `opened` | The bytes were parsed and are on screen. |
| `dirty` (`dirty`) | Unsaved changes, per the engine's own signal. |
| `bytes` (`bytes`, `name`, `format`) | The document's bytes for the host to store. `format` is what they ARE. |
| `notice` (`message`) | Something the visitor should be told (a refused local open). |
| `error` (`message`) | A failed open, save or command; the parent shows it. |

## What the frame may not do

The frame never sees a token, a URL, a permission or a Drive id. It receives
bytes and a name, and it hands bytes and a name back. It also cannot write
anywhere: `writeBytes` in `officeEngine.ts` is the only storage path, and each
format has exactly one saver (`save_docx`, `save_xlsx`, `save_pptx` in
`suite/drive/api/unified.py`), each of which refuses a file that is not its own.

Both engines lose their own file commands in the frame, on purpose: the OpenCalc
page runs under the engine's `wopi` capability preset (`canOpen`/`canSaveAs`
false, `ownsFile` true), which withdraws `file.new`/`file.open`/`file.save` and
every `file.download.*` at the command layer; the element arrangement hides the
same ids by prefix; and OpenPresent's `open` hook answers with a notice instead
of a file picker. A workbook opened locally into a frame that then saves would
land on top of the Drive one — the data-loss path this contract exists to close.
