// SPDX-License-Identifier: Apache-2.0
// The host seam for the AI platform, taken from OpenDoc's `ai_platform.mjs`.
//
// WHAT IS PORTED AND WHAT IS NOT. The provider contract, its adapters, the
// channel, the BYOK settings dialog, the edit-mode policy and the catalogue are
// OpenDoc's own files, copied unchanged (`ai_provider.mjs`,
// `ai_provider_adapters.mjs`, `ai_provider_channel.mjs`, `ai_settings.mjs`,
// `ai_edit_mode.mjs`, `radio_group.mjs`, `ribbon_nav.mjs`, `i18n.mjs`,
// `ai_strings.mjs`). OpenDoc's `ai_platform.mjs` is NOT copied, because most of
// it is the plugin platform (`plugin_platform.mjs`, WebMCP, add-in proofing)
// which has no counterpart here; what remains — build the provider service,
// register the catalogue, wire the settings form — is this file.
//
// THE ONE DELIBERATE DEVIATION, and why: OpenDoc refuses BYOK inside a frame
// (`framed` → `?aiProvider=off`), because a host that frames an editor is
// expected to lend its own model over `postMessage`. The Suite now IS that host:
// `hosts/openpresent/suite-host.js` installs `globalThis.suiteAiProvider`, which
// asks the Suite page over `suiteOffice`; the page calls the central LiteLLM
// gateway with the org key. Framed editors therefore report `framed: true` and
// use the host callback, while a standalone page keeps its own settings.
import { setCatalogue, setLocale } from "./i18n.mjs";
import { AI_STRINGS } from "./ai_strings.mjs";
import { AI_DOCK_STRINGS } from "./ai_dock_strings.mjs";
import { createAiProviders } from "./ai_provider_channel.mjs";
import { loadAiSettings } from "./ai_settings.mjs";

/** See the header: the Suite lends its central gateway to framed editors. */
const HOST_LENDS_MODEL = true;

let catalogued = false;

/** Registers OpenDoc's English AI catalogue once per page. Idempotent. */
export function installCatalogue() {
  if (catalogued) return;
  catalogued = true;
  // Upstream's strings first, then this dock's own. The second wins where it
  // repeats a key, and `ai_dock_strings.mjs` repeats exactly one on purpose
  // (`ai.panel.title`).
  setCatalogue("en", { ...AI_STRINGS, ...AI_DOCK_STRINGS });
  try {
    setLocale(String(navigator.language || "en"));
  } catch {
    /* a locale tag the catalogue does not know falls back to English */
  }
}

/** What this page was told about AI, in OpenDoc's `hostConfig()` shape. */
export function hostConfig() {
  let params = null;
  try {
    params = new URLSearchParams(location.search);
  } catch {
    params = null;
  }
  return {
    ai: params?.get("ai") ?? "",
    aiProvider: params?.get("aiProvider") ?? "",
    framed: HOST_LENDS_MODEL && window.top !== window.self,
  };
}

/** Whether this page may hold a key (`ai_platform.mjs` `byokAllowedFor`). Pure. */
export function byokAllowedFor(config) {
  const mode = String(config?.aiProvider ?? "").toLowerCase();
  return !config?.framed && mode !== "off" && mode !== "host";
}

/**
 * The page's provider service — the same one OpenDoc builds, with the same
 * resolution order, minus the host channels this page has none of.
 */
export function createProviders() {
  installCatalogue();
  const config = hostConfig();
  return createAiProviders({
    config,
    framed: !!config.framed,
    settings: () => loadAiSettings(),
    // The Suite page lends the model over a host callback, so the
    // engine never holds a provider key.
    hostFn: () => globalThis.suiteAiProvider ?? null,
  });
}

/**
 * One chat turn as a Chat Completions request body — the contract's own shape,
 * so `checkRequest` bounds it and every adapter can carry it. `stream` is on
 * when the dock wants the answer as it arrives, which is what the adapters' SSE
 * path is for (`onChunk`); the assembled answer is the same either way.
 */
export function chatRequest(settings, messages, { maxTokens = 1600, stream = false } = {}) {
  const body = {
    model: String(settings?.model ?? ""),
    messages: messages.map(({ role, content }) => ({ role, content: String(content ?? "") })),
    max_completion_tokens: maxTokens,
  };
  if (stream) body.stream = true;
  return body;
}

/** The text an adapter hands back for one streamed chunk or whole response. */
export function answerText(answer) {
  const choice = answer?.response?.choices?.[0] ?? null;
  const content = choice?.message?.content;
  if (typeof content === "string") return content;
  if (Array.isArray(content)) return content.map((part) => part?.text ?? "").join("");
  return "";
}

/** A streamed delta's text, from either a bare string or a chunk object. */
export function chunkText(chunk) {
  if (typeof chunk === "string") return chunk;
  const delta = chunk?.choices?.[0]?.delta?.content;
  if (typeof delta === "string") return delta;
  if (Array.isArray(delta)) return delta.map((part) => part?.text ?? "").join("");
  return "";
}
