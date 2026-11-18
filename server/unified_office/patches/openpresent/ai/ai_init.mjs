// SPDX-License-Identifier: Apache-2.0
// Starts the assistant dock on the engine page.
//
// The engine's entry point (`editor.js`) re-exports `./editor.core.js` and every
// sub-import carries no query string (`MNT-005`), so this module — imported from
// the page with no query either — shares that one instance. Reading
// `editor.core.js` from here therefore reads the editor's own `state` and
// `wasm`, not a second copy of them (the defect `editor.js`'s header describes).
//
// It mounts chrome and nothing else: the provider service is built on first
// open, and no request is made until the person sends something.
import { adapter } from "./ai_adapter.mjs";
import { mountAssistant } from "./ai_panel.mjs";

let mounted = null;

/** Mounts once per page. */
export function startAssistant() {
  if (mounted) return mounted;
  mounted = mountAssistant(adapter);
  return mounted;
}

if (typeof document !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => startAssistant(), { once: true });
  } else {
    startAssistant();
  }
}
