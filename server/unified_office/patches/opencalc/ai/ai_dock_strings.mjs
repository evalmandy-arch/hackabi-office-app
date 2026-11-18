// SPDX-License-Identifier: Apache-2.0
// The strings this dock asks for that OpenDoc's catalogue has no key for,
// because they are surfaces OpenDoc never had (a Send button, a provider form
// inside a panel). Kept apart from `ai_strings.mjs`, which is a straight
// extraction of OpenDoc's `locales/en.json` and is never edited: two files, two
// provenances, no doubt about which string came from where.
//
// Keys that DO exist upstream (`aiProvider.none`, `aiProvider.saved`,
// `aiProvider.testOk`, …) are not repeated here, with one deliberate
// exception — `ai.panel.title`, explained where it sits.
export const AI_DOCK_STRINGS = Object.freeze({
  // Upstream's value is "Assistant suggestion", which names OpenDoc's preview
  // card. This dock is not a suggestion card: it also answers questions, and
  // there is no redline behind it. The heading says what it is.
  "ai.panel.title": "Assistant",
  "ai.panel.send": "Send",
  "ai.panel.stop": "Stop",
  "ai.panel.close": "Close",
  "ai.panel.assistant": "Assistant",
  "ai.panel.you": "You",
  "ai.panel.insert": "Insert",
  "ai.panel.inserted": "Inserted",
  "ai.panel.replace": "Replace",
  "ai.panel.replaced": "Replaced",
  "ai.panel.insertRefused": "Cannot insert",
  "ai.panel.placeholder": "Ask about this file, or ask for the text to insert…",
  "ai.panel.ready": "Ready.",
  "aiProvider.settings": "Settings",
  "aiProvider.title": "AI provider",
  "aiProvider.preset": "Service",
  "aiProvider.custom": "Custom (OpenAI-compatible)",
  "aiProvider.url": "Endpoint",
  "aiProvider.model": "Model",
  "aiProvider.key": "API key",
  "aiProvider.legacy": "This server wants max_tokens (older builds)",
  "aiProvider.save": "Save",
  "aiProvider.test": "Test connection",
  "aiProvider.forget": "Forget key",
});
