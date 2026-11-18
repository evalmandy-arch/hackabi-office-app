# OpenPresent AI dock

The assistant that lives inside the presentation engine, beside `editor.js`.
Copied into the served `pptx/` tree by `scripts/build-openpresent.sh`; the dev
path is `scripts/install-ai-dock.sh`.

**Provenance:** `CasualOffice/opendoc` @ `5ac261ceadbb0fa0bcbe729ce3c2e20721756949`,
Apache-2.0. See `THIRD_PARTY_NOTICES/README.md` and `docs/DECISION-REVISIONS.md`
(ADR-REV-010).

| File | Origin |
|---|---|
| `ai_provider.mjs` | OpenDoc `webapp/src/`, verbatim |
| `ai_provider_adapters.mjs` | verbatim |
| `ai_provider_channel.mjs` | verbatim |
| `ai_settings.mjs` | verbatim |
| `ai_edit_mode.mjs` | verbatim |
| `radio_group.mjs` | verbatim |
| `ribbon_nav.mjs` | verbatim |
| `i18n.mjs` | verbatim |
| `ai_strings.mjs` | `webapp/locales/en.json`, `ai.*`/`aiProvider.*` only, values unchanged |
| `ai_host.mjs` | new — the provider-service part of upstream `ai_platform.mjs` |
| `ai_panel.mjs` | new — the dock surface (upstream's assistant needs `aiPreview` ops this engine has not) |
| `ai_adapter.mjs` | new — this engine's read and write paths |
| `ai_init.mjs` | new — mounts the dock |
| `ai_dock.css` | new — theme bridge over `--op-*`; a `<link>`, never an inline `<style>` (this page sends `style-src 'self'`) |
| `ai_dock_strings.mjs` | new — only the strings upstream has no key for |

## The adapter

`ai_adapter.mjs` is the only file that may differ between engines. Here:
`context()` reads the current slide's text bodies through the render worker
(`text_length` + `text_slice`); `insert(text)` appends to the selected text box,
or, with nothing selected, builds a text box with `insert_shape` and fills it.
Both go through `text_replace_all`, the engine's whole-body write, so one undo
restores what was there. `replace(text)` overwrites the selected text box and is
offered only when one is selected (`canReplace()`), because replacing is
destructive and must not hide behind Insert.

`insert_shape(index, kind, x, y, cx, cy)` cannot carry text, and
`selection.refresh()` can answer with the shape list one mutation stale: the new
shape's text part is resolved with `text_hit` at its centre (what `boxes()` does)
and the write is verified by reading the text back. Do not trust a highlight as
proof that text landed.
