// SPDX-License-Identifier: Apache-2.0
// OpenCalc's half of the shared Settings dialog.
//
// The engine already has every control this dialog needs; they were in two
// places — View ▸ Theme, and the small panel behind the gear — and the rest of
// the preferences the product asks about (name, language, accent) had no one
// address. This file is the adapter, not a second implementation: theme and
// accent go to the engine's own `applyTheme`/`applyAccent`, language to the
// engine's catalogue, and the name to the identity comments are signed with.
//
// It imports `editor.core.js` by its canonical URL, so this is the editor's own
// module instance, never a second copy with its own state.
import {
  BUILD,
  applyAccent,
  applyTheme,
  availableLocales,
  commentAuthor,
  currentTheme,
  locale,
  setCommentAuthor,
  setLocale,
} from "../editor.core.js";
import { loadAiSettings } from "../ai/ai_settings.mjs";
import { startAssistant } from "../ai/ai_init.mjs";
import { installSettings } from "./settings.mjs";

const ACCENTS = Object.freeze([
  { name: "Green", value: "#0e7a55" },
  { name: "Blue", value: "#2f6df6" },
  { name: "Pink", value: "#db2777" },
  { name: "Amber", value: "#f59e0b" },
  { name: "Violet", value: "#8b5cf6" },
]);

/// The languages the engine actually carries. A catalogue a host has installed
/// is in here; a build with English alone offers no picker rather than a select
/// with one row.
function languageOptions() {
  let codes = [];
  try {
    codes = availableLocales();
  } catch {
    codes = ["en-US"];
  }
  return codes.map((code) => {
    let label = code;
    try {
      label = new Intl.DisplayNames([code], { type: "language" }).of(code.split("-")[0]) || code;
    } catch {
      /* an unknown tag keeps its code, which is still choosable */
    }
    return [code, label];
  });
}

function accentNow() {
  try {
    return localStorage.getItem("oc-accent") || ACCENTS[0].value;
  } catch {
    return ACCENTS[0].value;
  }
}

const framed = window.top !== window.self;

installSettings({
  engine: "OpenCalc",
  // The engine's own build constant is "dev" unless a host passes `?v=`; the
  // dialog falls back to the deployed `build-info.txt` for the real one.
  version: BUILD && BUILD !== "dev" ? String(BUILD) : "",
  links: [
    ["Source code", "https://github.com/CasualOffice/opencalc"],
    ["Report an issue", "https://github.com/CasualOffice/opencalc/issues"],
  ],
  theme: {
    options: [["auto", "System"], ["light", "Light"], ["dark", "Dark"]],
    get: () => currentTheme(),
    set: (value) => applyTheme(value),
  },
  accent: {
    options: ACCENTS,
    get: accentNow,
    set: (value) => applyAccent(value),
  },
  locale: {
    options: languageOptions(),
    get: () => locale,
    set: (value) => setLocale(value),
  },
  identity: {
    get: () => commentAuthor(),
    set: (value) => setCommentAuthor(String(value || "").trim().slice(0, 255)),
    help: "Shown on comments you add to a cell.",
  },
  saving: {
    // Drafts are the engine's own and stop when the editor is part of another
    // page (`editor.drafts.js`, `editorIsThePage`). The file belongs to the
    // host, so the host's Save is the save.
    enabled: !framed,
    note: framed
      ? "Off here: this editor is part of another page, so its file belongs to the host and Save writes to your Suite Drive."
      : "Kept in this browser for up to 24 hours and never uploaded. The cadence is the engine's.",
    destination: "Your Suite Drive",
  },
  ai: {
    configured: () => !!loadAiSettings()?.baseUrl,
    open: () => startAssistant().openSettings(),
  },
  proofing: {
    note: "This editor does not check spelling or grammar yet. A cell holds a value, so the browser's spell checker is off in the grid.",
  },
  autocorrect: {
    note: "This editor does not replace text as you type: a cell holds exactly what you enter, and undo reverses one edit.",
  },
  addins: {
    note: "No add-ins are installed. This editor does not load third-party add-ins.",
  },
});
