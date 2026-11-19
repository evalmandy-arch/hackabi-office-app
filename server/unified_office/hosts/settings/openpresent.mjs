// SPDX-License-Identifier: Apache-2.0
// OpenPresent's half of the shared Settings dialog.
//
// The deck engine's preferences existed as one backstage page behind File ▸
// Options; the gear this file adds to the header opens the same dialog Doc and
// Sheets use, and the Options rail item delegates to it as well (the patch in
// `patches/openpresent/0001-suite-settings.patch`). Theme goes through the
// engine's own command so its `op.theme` storage stays the one record of the
// choice; the name goes to `editor.author.js`, the identity comments are signed
// with.
import * as author from "../editor.author.js";
import { loadAiSettings } from "../ai/ai_settings.mjs";
import { startAssistant } from "../ai/ai_init.mjs";
import { installSettings } from "./settings.mjs";

const ACCENTS = Object.freeze([
  { name: "Teal", value: "#0e7490" },
  { name: "Blue", value: "#2f6df6" },
  { name: "Green", value: "#0e7a55" },
  { name: "Rose", value: "#d64562" },
  { name: "Amber", value: "#c88a1a" },
]);

const ACCENT_KEY = "op.accent";

function themeNow() {
  return document.documentElement.dataset.theme || "auto";
}

function themeSet(value) {
  const command = globalThis.openpresentEditor?.runCommand;
  if (typeof command === "function") {
    command.call(globalThis.openpresentEditor, `view.theme.${value}`);
  } else {
    if (value === "auto") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = value;
    try { localStorage.setItem("op.theme", value); } catch { /* private mode */ }
  }
  // The hover shade leans the other way in a dark theme, so the ramp is
  // recomputed for the theme that is now on screen.
  applyAccentValue(accentNow());
}

function accentNow() {
  try {
    return localStorage.getItem(ACCENT_KEY) || ACCENTS[0].value;
  } catch {
    return ACCENTS[0].value;
  }
}

/// The engine keeps four accent tokens that its CSS assumes were chosen as a
/// set. Setting only the base leaves the default teal on hover and on filled
/// buttons, so the derived shades are set here too.
function applyAccentValue(value) {
  const dark = document.documentElement.dataset.theme === "dark"
    || (!document.documentElement.dataset.theme
      && window.matchMedia?.("(prefers-color-scheme: dark)")?.matches);
  const root = document.documentElement.style;
  root.setProperty("--op-accent-color", value);
  root.setProperty("--op-accent-fill-color", `color-mix(in srgb, ${value}, #000 28%)`);
  root.setProperty("--op-accent-hover-color", `color-mix(in srgb, ${value}, ${dark ? "#fff" : "#000"} 18%)`);
}

function accentSet(value) {
  applyAccentValue(value);
  try { localStorage.setItem(ACCENT_KEY, value); } catch { /* private mode */ }
}

// Restore a previously chosen accent: the engine itself has no record of it.
try {
  const saved = localStorage.getItem(ACCENT_KEY);
  if (saved) applyAccentValue(saved);
} catch { /* private mode */ }

/// A gear at the right end of the title row, where Doc and Sheets keep it.
function addHeaderGear() {
  const right = document.querySelector(".header-right");
  if (!right || right.querySelector(".suite-settings-gear")) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "bar-btn suite-settings-gear";
  button.title = "Settings";
  button.setAttribute("aria-label", "Settings");
  // Built as nodes, never markup: the engines' rule is that no string reaches
  // the DOM as HTML.
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("width", "18");
  svg.setAttribute("height", "18");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.4");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  circle.setAttribute("cx", "10");
  circle.setAttribute("cy", "10");
  circle.setAttribute("r", "2.6");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M15.9 12.2a1.4 1.4 0 0 0 .28 1.54l.05.05a1.7 1.7 0 1 1-2.4 2.4l-.05-.05a1.4 1.4 0 0 0-1.54-.28 1.4 1.4 0 0 0-.85 1.28v.14a1.7 1.7 0 1 1-3.4 0v-.07a1.4 1.4 0 0 0-.92-1.28 1.4 1.4 0 0 0-1.54.28l-.05.05a1.7 1.7 0 1 1-2.4-2.4l.05-.05a1.4 1.4 0 0 0 .28-1.54 1.4 1.4 0 0 0-1.28-.85H2.1a1.7 1.7 0 1 1 0-3.4h.07a1.4 1.4 0 0 0 1.28-.92 1.4 1.4 0 0 0-.28-1.54l-.05-.05a1.7 1.7 0 1 1 2.4-2.4l.05.05a1.4 1.4 0 0 0 1.54.28h.07a1.4 1.4 0 0 0 .85-1.28V2.1a1.7 1.7 0 1 1 3.4 0v.07a1.4 1.4 0 0 0 .85 1.28 1.4 1.4 0 0 0 1.54-.28l.05-.05a1.7 1.7 0 1 1 2.4 2.4l-.05.05a1.4 1.4 0 0 0-.28 1.54v.07a1.4 1.4 0 0 0 1.28.85h.14a1.7 1.7 0 1 1 0 3.4h-.07a1.4 1.4 0 0 0-1.28.85z");
  svg.append(circle, path);
  button.append(svg);
  button.addEventListener("click", () => globalThis.__suiteSettings?.open());
  right.append(button);
}

const framed = window.top !== window.self;

installSettings({
  engine: "OpenPresent",
  // The deck engine carries no build constant; the dialog reads the deployed
  // `build-info.txt` beside `editor.html` for the real one.
  links: [
    ["Source code", "https://github.com/CasualOffice/openpresent"],
    ["Report an issue", "https://github.com/CasualOffice/openpresent/issues"],
  ],
  theme: {
    options: [["auto", "System"], ["light", "Light"], ["dark", "Dark"]],
    get: themeNow,
    set: themeSet,
  },
  accent: {
    options: ACCENTS,
    get: accentNow,
    set: accentSet,
  },
  identity: {
    get: () => author.author().name,
    set: (value) => author.setName(String(value || "")),
    help: "Shown on the comments you add.",
  },
  saving: {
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
    note: "This editor does not check spelling or grammar yet.",
  },
  autocorrect: {
    note: "This editor does not replace text as you type.",
  },
  addins: {
    note: "No add-ins are installed. This editor does not load third-party add-ins.",
  },
});

addHeaderGear();
