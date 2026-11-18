# OpenCalc AI dock

The assistant that lives inside the spreadsheet engine, beside `editor.js`.
Copied into the served `xlsx/` tree by `scripts/build-opencalc.sh`; the dev path
is `scripts/install-ai-dock.sh`.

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
| `ai_dock.css` | new — theme bridge over `--oc-*`; a `<link>`, never an inline `<style>` |
| `ai_dock_strings.mjs` | new — only the strings upstream has no key for |

## The adapter

`ai_adapter.mjs` is the only file that may differ between engines. Here:
`context()` describes the sheet, selection and a small window of values;
`insert(text)` pastes one TSV block at the anchor with `session_paste_tsv` +
`draw()`, so the engine recalculates and records one undo step. A protected
sheet is refused in the engine's own words. There is no `replace`: a sheet has
no "selected paragraph" to overwrite, so the dock offers only Insert.

Keep every write on an engine primitive. Do not write cells from this module.
