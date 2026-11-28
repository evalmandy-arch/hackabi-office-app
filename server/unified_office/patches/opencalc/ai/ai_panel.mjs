// SPDX-License-Identifier: Apache-2.0
// The AI assistant dock, engine-side.
//
// WHERE THIS COMES FROM. OpenDoc's assistant is three surfaces: the provider
// platform (`ai_platform.mjs`), the private preview card (`ai_assistant.mjs`)
// and the streaming co-editor (`ai_coeditor.mjs`). The platform is ported
// unchanged (`ai_host.mjs` builds the same service). This file is the other
// two, re-seated on a spreadsheet and a deck:
//
//   * the CARD, not the redline. OpenDoc can compile an assistant proposal into
//     tracked changes because its engine has `aiPreview`/`aiAccept`/`aiTurn*`.
//     Neither OpenCalc nor OpenPresent has any AI op in its WebAssembly (checked:
//     `strings …/casual_calc_wasm_bg.wasm | grep aiTurn` is empty in both), so a
//     suggestion cannot be an engine object here. The equivalent guarantee is
//     kept by the same rule OpenDoc's card follows: NOTHING reaches the document
//     until the person presses a button. The answer arrives in the transcript,
//     and each answer carries one explicit "Insert" action that calls the
//     engine's own write path (`adapter.insert`). Where the engine has a text
//     selection it can rewrite, a separate "Replace" is offered too, because
//     replacing is destructive and must not hide behind Insert. Discard is
//     simply not pressing either.
//   * the STREAM, the composer, the stop button and the transcript, as
//     `ai_coeditor.mjs` has them, over the same `providers.complete` with
//     `onChunk`.
//   * the SETTINGS form, with the exact ids `ai_settings.mjs` binds. There is no
//     "AI edits as: Suggestions | Direct" group here, deliberately: these engines
//     have no tracked changes, so offering the choice would be a control that
//     changes nothing. `ai_settings.mjs` omits the group when `#aiEditAs` is
//     absent, which is the case below.
//
// Nothing runs at boot: the provider service is built on first open and makes no
// request until the person sends something (OpenDoc's owner rule, 2026-10-30).
import {
  AI_PRESETS,
  AI_SETTINGS_KEY,
  createAiSettingsDialog,
  loadAiSettings,
} from "./ai_settings.mjs";
import { answerText, byokAllowedFor, chatRequest, chunkText, createProviders, hostConfig, installCatalogue } from "./ai_host.mjs";
import { t } from "./i18n.mjs";

const STYLE_HREF = new URL("./ai_dock.css", import.meta.url).href;
const STYLE_ID = "casualAiStyle";
const MAX_TURNS = 24;

/**
 * Adds the dock's stylesheet, once.
 *
 * A `<link>`, not an inlined `<style>`: OpenPresent ships
 * `Content-Security-Policy: style-src 'self'`, which blocks both a `<style>`
 * element and an inline `style=` assignment, so the CSS has to arrive as a
 * same-origin stylesheet.
 */
function installStyleSheet() {
  if (document.getElementById(STYLE_ID)) return;
  const link = document.createElement("link");
  link.id = STYLE_ID;
  link.rel = "stylesheet";
  link.href = STYLE_HREF;
  document.head.append(link);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** The settings markup `ai_settings.mjs` binds, by id. */
function settingsMarkup() {
  const root = el("section", "casual-ai-settings");
  root.hidden = true;
  root.id = "aiProviderSection";
  root.append(el("h3", "", t("aiProvider.title") || "AI provider"));

  const managed = el("p", "");
  managed.id = "aiProviderManaged";
  managed.hidden = true;

  const form = el("div", "casual-ai-contents");
  form.id = "aiProviderForm";

  const presetLabel = el("label", "", t("aiProvider.preset") || "Service");
  const preset = el("select", "");
  preset.id = "aiProviderPreset";
  for (const p of AI_PRESETS) {
    const option = el("option", "", p.id === "custom" ? (t("aiProvider.custom") || "Custom") : p.id);
    option.value = p.id;
    preset.append(option);
  }
  presetLabel.append(preset);

  const urlLabel = el("label", "", t("aiProvider.url") || "Endpoint");
  const url = el("input", "");
  url.id = "aiProviderUrl";
  url.type = "url";
  url.spellcheck = false;
  url.autocomplete = "off";
  urlLabel.append(url);

  const modelLabel = el("label", "", t("aiProvider.model") || "Model");
  const model = el("input", "");
  model.id = "aiProviderModel";
  model.spellcheck = false;
  model.autocomplete = "off";
  modelLabel.append(model);

  const keyLabel = el("label", "", t("aiProvider.key") || "API key");
  const key = el("input", "");
  key.id = "aiProviderKey";
  key.type = "password";
  key.autocomplete = "off";
  keyLabel.append(key);

  const keyNote = el("p", "");
  keyNote.id = "aiProviderKeyNote";

  const legacyLabel = el("label", "casual-ai-check");
  const legacy = el("input", "");
  legacy.id = "aiProviderLegacy";
  legacy.type = "checkbox";
  legacyLabel.append(legacy, document.createTextNode(t("aiProvider.legacy") || "Use max_tokens (older servers)"));

  const disclosure = el("p", "");
  disclosure.id = "aiProviderDisclosure";
  const status = el("p", "");
  status.id = "aiProviderStatus";
  status.setAttribute("role", "status");

  const actions = el("div", "casual-ai-row");
  const save = el("button", "casual-ai-primary", t("aiProvider.save") || "Save");
  save.id = "aiProviderSave";
  save.type = "button";
  const test = el("button", "casual-ai-btn", t("aiProvider.test") || "Test connection");
  test.id = "aiProviderTest";
  test.type = "button";
  const forget = el("button", "casual-ai-btn", t("aiProvider.forget") || "Forget key");
  forget.id = "aiProviderForget";
  forget.type = "button";
  const back = el("button", "casual-ai-btn", t("ai.panel.close") || "Done");
  back.type = "button";
  back.addEventListener("click", () => {
    root.hidden = true;
  });
  actions.append(save, test, forget, back);

  form.append(presetLabel, urlLabel, modelLabel, keyLabel, keyNote, legacyLabel);
  root.append(managed, form, disclosure, status, actions);
  return root;
}

/**
 * Mounts the dock on the engine page.
 *
 * @param {{appName: string, context: () => {title: string, body: string},
 *          insert: (text: string) => Promise<{ok: boolean, message: string}>,
 *          replace?: (text: string) => Promise<{ok: boolean, message: string}>,
 *          canReplace?: () => boolean,
 *          canEdit: () => boolean}} adapter
 */
export function mountAssistant(adapter) {
  installCatalogue();
  installStyleSheet();

  // The Suite host draws the one AI drawer. Keep the engine's own write path
  // (one undo step) but hand it to the host over postMessage; the dock CSS is
  // hidden so there is never a second AI UI on screen.
  globalThis.__suiteAiWrite = Object.freeze({
    insert: (text) => Promise.resolve(adapter.insert(text)),
    replace: (text) => adapter.replace
      ? Promise.resolve(adapter.replace(text))
      : Promise.resolve({ ok: false, message: "Replacing is not available here." }),
  });

  let providers = null;
  let settingsDialog = null;
  let controller = null;
  let busy = false;
  let transcript = [];

  const rail = el("button", "casual-ai-rail", "AI");
  rail.type = "button";
  rail.setAttribute("aria-expanded", "false");
  rail.setAttribute("aria-label", `${adapter.appName} AI assistant`);

  const dock = el("aside", "casual-ai-dock");
  dock.hidden = true;
  dock.setAttribute("role", "complementary");
  dock.setAttribute("aria-label", `${adapter.appName} AI assistant`);

  const head = el("header", "casual-ai-head");
  const title = el("h2", "", t("ai.panel.title") || "Assistant");
  const settingsBtn = el("button", "casual-ai-btn", t("aiProvider.settings") || "Settings");
  settingsBtn.type = "button";
  const closeBtn = el("button", "casual-ai-btn", "✕");
  closeBtn.type = "button";
  closeBtn.setAttribute("aria-label", t("ai.panel.close") || "Close");
  head.append(title, settingsBtn, closeBtn);

  const log = el("div", "casual-ai-log");
  log.setAttribute("role", "log");
  log.setAttribute("aria-live", "polite");

  const compose = el("div", "casual-ai-compose");
  const input = el("textarea", "");
  input.rows = 3;
  input.placeholder = t("ai.panel.placeholder") || "Ask about this file, or ask for the text to insert…";
  const row = el("div", "casual-ai-row");
  const note = el("span", "casual-ai-note", "");
  const stop = el("button", "casual-ai-btn", t("ai.panel.stop") || "Stop");
  stop.type = "button";
  stop.hidden = true;
  const send = el("button", "casual-ai-primary", t("ai.panel.send") || "Send");
  send.type = "button";
  row.append(note, stop, send);
  compose.append(input, row);

  const settings = settingsMarkup();
  dock.append(head, log, compose, settings);
  document.body.append(rail, dock);

  function ensureProviders() {
    if (providers) return providers;
    providers = createProviders();
    const config = hostConfig();
    const allowed = byokAllowedFor(config);
    settingsDialog = createAiSettingsDialog({
      registerModal: () => null,
      fallbackFocus: () => settingsBtn,
      t,
      providers,
      byokAllowed: allowed,
      onChange: () => reflectNote(),
    });
    reflectNote();
    return providers;
  }

  function reflectNote() {
    // In a Suite frame the host lends the model and BYOK is deliberately off,
    // so localStorage is not the readiness signal any more.
    const configured = !!providers?.available?.();
    note.textContent = configured
      ? (t("ai.panel.ready") || "")
      : (t("aiProvider.none") || "No AI provider is configured yet.");
    send.disabled = busy;
    try {
      localStorage.getItem(AI_SETTINGS_KEY);
    } catch {
      note.textContent = t("aiProvider.savedPage") || note.textContent;
    }
  }

  /// Opens the provider form even while the dock is shut: the Settings dialog's
  /// AI page reaches it through `startAssistant()`, so one provider editor serves
  /// both entry points.
  function openSettings() {
    // Called from the provider button inside the dock and from the shared
    // Settings dialog outside it, so the dock is shown first either way.
    open();
    ensureProviders();
    settings.hidden = false;
    settingsDialog.open();
    settings.scrollIntoView({ block: "nearest" });
    reflectNote();
  }

  function addTurn(role) {
    const turn = el("div", "casual-ai-turn");
    turn.dataset.role = role;
    const who = el("div", "casual-ai-who", role === "you" ? t("ai.panel.you") : t("ai.panel.assistant"));
    const text = el("p", "casual-ai-text", "");
    const actions = el("div", "casual-ai-row");
    turn.append(who, text, actions);
    log.append(turn);
    log.scrollTop = log.scrollHeight;
    return { turn, text, actions };
  }

  async function sendTurn() {
    const question = input.value.trim();
    if (!question || busy) return;
    ensureProviders();
    if (!providers.available()) {
      settings.hidden = false;
      settingsDialog.open();
      reflectNote();
      return;
    }
    // An empty object is fine: a host provider ignores the endpoint/model and
    // resolves credentials on the Suite side.
    const stored = loadAiSettings() || {};
    busy = true;
    send.disabled = true;
    stop.hidden = false;
    input.value = "";

    const mine = addTurn("you");
    mine.text.textContent = question;
    const reply = addTurn("ai");
    const answerNode = reply.text;
    answerNode.textContent = "";
    controller = new AbortController();

    const ctx = adapter.context();
    transcript.push({ role: "user", content: question });
    if (transcript.length > MAX_TURNS) transcript = transcript.slice(-MAX_TURNS);

    const system = [
      `You are the assistant inside ${adapter.appName}, part of the Casual Office suite.`,
      "Answer in the user's language. Be concise and concrete.",
      "When the user asks for content to put in the file, give exactly the text to insert:",
      adapter.insertFormat,
      "Do not wrap the insertable text in code fences or add commentary around it.",
      ctx.title,
      ctx.body,
    ]
      .filter(Boolean)
      .join("\n\n");

    const answer = await providers
      .complete(
        chatRequest(stored, [{ role: "system", content: system }, ...transcript], { stream: true }),
        {
          signal: controller.signal,
          purpose: "chat",
          onChunk: (chunk) => {
            const delta = chunkText(chunk);
            if (!delta) return;
            answerNode.textContent += delta;
            log.scrollTop = log.scrollHeight;
          },
        },
      )
      // A rejection (an abort, a transport that threw outside the provider's own
      // error mapping) must still release the composer: one failed turn may not
      // leave the dock unable to send another.
      .catch((error) => ({ ok: false, error: { message: String(error?.message ?? error) } }));

    busy = false;
    send.disabled = false;
    stop.hidden = true;
    controller = null;

    if (!answer.ok) {
      const message = answer.error?.message ?? t("aiProvider.error.unknown") ?? "The provider refused.";
      answerNode.textContent = answerNode.textContent || message;
      reply.turn.dataset.failed = "true";
      return;
    }

    const final = answerText(answer).trim();
    if (final) answerNode.textContent = final;
    transcript.push({ role: "assistant", content: answerNode.textContent });
    if (transcript.length > MAX_TURNS) transcript = transcript.slice(-MAX_TURNS);

    const insert = el("button", "casual-ai-btn", t("ai.panel.insert") || "Insert");
    insert.type = "button";
    insert.addEventListener("click", async () => {
      insert.disabled = true;
      const result = await adapter.insert(answerNode.textContent);
      insert.textContent = result.ok ? (t("ai.panel.inserted") || "Inserted") : (t("ai.panel.insertRefused") || "Cannot insert");
      insert.title = result.message ?? "";
      if (!result.ok) insert.disabled = false;
    });
    reply.actions.append(insert);

    // A destructive choice is offered only where it is possible and only on
    // request: these engines have no tracked changes, so replacing a text box
    // must never be what "Insert" silently does.
    if (typeof adapter.replace === "function" && adapter.canReplace?.()) {
      const replace = el("button", "casual-ai-btn", t("ai.panel.replace") || "Replace");
      replace.type = "button";
      replace.addEventListener("click", async () => {
        replace.disabled = true;
        const result = await adapter.replace(answerNode.textContent);
        replace.textContent = result.ok ? (t("ai.panel.replaced") || "Replaced") : (t("ai.panel.insertRefused") || "Cannot insert");
        replace.title = result.message ?? "";
        if (!result.ok) replace.disabled = false;
        else insert.disabled = true;
      });
      reply.actions.append(replace);
    }
  }

  function open() {
    rail.setAttribute("aria-expanded", "true");
    dock.hidden = false;
    ensureProviders();
    reflectNote();
    settings.hidden = true;
    input.focus({ preventScroll: true });
  }

  function close() {
    rail.setAttribute("aria-expanded", "false");
    dock.hidden = true;
    controller?.abort();
  }

  rail.addEventListener("click", open);
  closeBtn.addEventListener("click", close);
  settingsBtn.addEventListener("click", openSettings);
  send.addEventListener("click", () => void sendTurn());
  stop.addEventListener("click", () => controller?.abort());
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void sendTurn();
    } else if (event.key === "Escape") {
      event.stopPropagation();
      close();
    }
  });
  dock.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !settings.hidden) {
      event.stopPropagation();
      settings.hidden = true;
    }
  });
  // The engine's own shortcut, so the dock is reachable without the mouse.
  document.addEventListener("keydown", (event) => {
    if (event.key.toLowerCase() === "a" && event.shiftKey && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      if (dock.hidden) open();
      else close();
    }
  });

  reflectNote();
  return { open, close, openSettings };
}
