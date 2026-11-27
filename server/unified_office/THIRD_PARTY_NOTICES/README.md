No upstream source code is vendored in this starter archive. `upstreams/sources.json` lists repositories to fetch and inspect. Once source is extracted/vendor-copied, preserve each project's LICENSE/NOTICE files and record exact source commits and modified paths here.

---

## OpenDoc — AI provider platform (vendored into the two other engines)

**Source:** `CasualOffice/opendoc`, commit `5ac261ceadbb0fa0bcbe729ce3c2e20721756949`
(2026-11-05, the pin in `upstreams/upstreams.lock.json`), **Apache-2.0**.

**Vendored paths (verbatim — no edits; line endings LF per `.gitattributes`):**

| Destination | Upstream path |
|---|---|
| `patches/opencalc/ai/ai_provider.mjs` | `webapp/src/ai_provider.mjs` |
| `patches/opencalc/ai/ai_provider_adapters.mjs` | `webapp/src/ai_provider_adapters.mjs` |
| `patches/opencalc/ai/ai_provider_channel.mjs` | `webapp/src/ai_provider_channel.mjs` |
| `patches/opencalc/ai/ai_settings.mjs` | `webapp/src/ai_settings.mjs` |
| `patches/opencalc/ai/ai_edit_mode.mjs` | `webapp/src/ai_edit_mode.mjs` |
| `patches/opencalc/ai/radio_group.mjs` | `webapp/src/radio_group.mjs` |
| `patches/opencalc/ai/ribbon_nav.mjs` | `webapp/src/ribbon_nav.mjs` |
| `patches/opencalc/ai/i18n.mjs` | `webapp/src/i18n.mjs` |

`patches/openpresent/ai/` holds the same eight files, verbatim.

**Extracted (not modified, only selected):** `patches/{opencalc,openpresent}/ai/ai_strings.mjs`
is the `ai.*` / `aiProvider.*` subset of `webapp/locales/en.json` at the same commit,
emitted as a frozen catalogue. Values are unchanged; the one override lives in
`ai_dock_strings.mjs` and is documented there.

**New files, not upstream:** `ai_host.mjs`, `ai_panel.mjs`, `ai_adapter.mjs`,
`ai_init.mjs`, `ai_dock.css`, `ai_dock_strings.mjs` (all `Apache-2.0`, marked with
an SPDX header). `ai_host.mjs` re-implements the provider-service part of
upstream's `ai_platform.mjs`; `ai_panel.mjs` re-implements the dock surface of
`ai_assistant.mjs`/`ai_coeditor.mjs` on engines that have no `aiPreview`/`aiTurn*`
ops. Decisions and the exact deviations are in `docs/DECISION-REVISIONS.md`
(ADR-REV-010).

**Modified upstream behaviour:** none in the vendored eight. The only deviation is
in the new `ai_host.mjs`, which reports `framed: false`
(`HOST_LENDS_MODEL = false`) because the Suite implements no `aiProvider`
`postMessage` channel to lend a model over.

---

## GenOffice — agent core (spike, vendored into the Suite frontend)

**Source:** `genspark-ai/genoffice`, commit
`19a389b39be75f611ec21dcda4a7b91a658239d2` (2026-11-14, the pin in
`upstreams/upstreams.lock.json`), **Apache-2.0**. `ee/**` is excluded (separate
licence: development/testing only, no production or hosted use).

**Vendored paths (verbatim):** `server/frontend/src/ai/agent-core/src/*.ts` from
`packages/agent-core/src/`, `server/frontend/src/ai/agent-core/tests/*.test.ts`
from `packages/agent-core/tests/`, plus that package's `LICENSE` and
`package.json`. Nothing from `packages/ai-provider`, `packages/cli`, any app's
`AiPanel.tsx` or `ee/**` was copied.

**One build-only edit:** `agent-core/tsconfig.json` now extends
`../../../tsconfig.json` (the Suite frontend config) instead of GenOffice's
`../../tsconfig.base.json`, which is not vendored. No source or test file was
edited. `vitest.config.ts` is kept upstream.

**Suite-authored files:** `server/frontend/src/ai/suiteAgentTransport.ts`,
`server/frontend/src/ai/suiteSkill.ts` and `agent.spike.test.ts` are new files,
not upstream code. They implement the transport/skill seam against Frappe and
the central LiteLLM gateway. See `docs/GENOFFICE-AI-EXTRACTION-AUDIT.md`.
