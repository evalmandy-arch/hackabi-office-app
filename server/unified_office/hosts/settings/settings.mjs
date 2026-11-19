// SPDX-License-Identifier: Apache-2.0
// The one Settings dialog Doc, Sheets and Slides put on screen.
//
// OpenDoc has had this card since docs/124: six pages down the left — General,
// Proofing, AutoCorrect, Saving, AI and add-ins, About — and a footer that says
// changes apply as they are made. Sheets had a small popover beside the gear and
// Slides had one backstage page, so the same product asked one person to learn
// three places for one question. This module is that one place.
//
// It is engine-side on purpose. The dialog is inside the frame, in the engine's
// own chrome, and it talks to the engine through the adapter an engine supplies
// (`opencalc.mjs`, `openpresent.mjs`); it never reaches across the frame and
// knows nothing about Drive. A page adds one module script and nothing in the
// engine's source changes except the entry point that opens it.
//
// What each page offers is the adapter's answer, not this file's guess. A page
// an engine cannot honour says what is missing in a sentence rather than drawing
// a control that does nothing. The six page names stay the same everywhere,
// because the point is that the question is in the same place.

const TABS = Object.freeze([
  { id: "general", label: "General" },
  { id: "proofing", label: "Proofing" },
  { id: "autocorrect", label: "AutoCorrect" },
  { id: "saving", label: "Saving" },
  { id: "ai", label: "AI and add-ins" },
  { id: "about", label: "About" },
]);

const STYLE_ID = "suiteSettingsStyle";

/// The build the deploy actually installed. Every engine tree carries a
/// `build-info.txt` beside `editor.html` (the build scripts write it and the
/// deploy refuses a tarball without one), so About can name the build that is
/// running instead of saying "dev". A page served without the file keeps
/// "dev" rather than inventing a number.
let buildVersion = "";
try {
  fetch(new URL("../build-info.txt", import.meta.url), { cache: "no-store" })
    .then((response) => (response.ok ? response.text() : ""))
    .then((text) => {
      const commit = /^commit:\s*([0-9a-f]{7,40})/mi.exec(text || "");
      if (commit) buildVersion = commit[1].slice(0, 12);
    })
    .catch(() => { /* served without one */ });
} catch {
  /* no fetch in a test harness */
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function safe(read, fallback) {
  try {
    return read();
  } catch {
    return fallback;
  }
}

/// The dialog's stylesheet arrives as a same-origin `<link>`: both engines send
/// `style-src 'self'`, which refuses a `<style>` element and an inline style.
function installStyleSheet() {
  if (document.getElementById(STYLE_ID)) return;
  const link = document.createElement("link");
  link.id = STYLE_ID;
  link.rel = "stylesheet";
  link.href = new URL("./settings.css", import.meta.url).href;
  document.head.append(link);
}

/**
 * Mounts the dialog once and publishes it as `globalThis.__suiteSettings`.
 *
 * The adapter is read at call time, never captured once, so a value that changes
 * elsewhere in the engine (a theme chosen from View ▸ Theme, a provider saved in
 * the AI dock) is what the dialog shows the next time it opens.
 */
export function installSettings(adapter) {
  if (globalThis.__suiteSettings) return globalThis.__suiteSettings;
  installStyleSheet();

  const refreshers = [];
  let activeTab = "general";
  let lastFocus = null;

  const root = el("div", "suite-settings");
  root.hidden = true;
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-modal", "true");
  root.setAttribute("aria-labelledby", "suiteSettingsTitle");

  const scrim = el("div", "suite-settings-scrim");
  const card = el("section", "suite-settings-card");

  const head = el("header", "suite-settings-head");
  const title = el("h2", "suite-settings-title", "Settings");
  title.id = "suiteSettingsTitle";
  head.append(title);

  const body = el("div", "suite-settings-body");
  const nav = el("nav", "suite-settings-nav");
  nav.setAttribute("role", "tablist");
  nav.setAttribute("aria-label", "Settings");
  nav.setAttribute("aria-orientation", "vertical");

  const main = el("div", "suite-settings-main");
  const pageHead = el("div", "suite-settings-page-head");
  const pageTitle = el("h3", "suite-settings-page-title", "General");
  const closeBtn = el("button", "suite-settings-close", "\u00d7");
  closeBtn.type = "button";
  closeBtn.title = "Close (Esc)";
  closeBtn.setAttribute("aria-label", "Close settings");
  pageHead.append(pageTitle, closeBtn);

  const pages = el("div", "suite-settings-pages");
  main.append(pageHead, pages);
  body.append(nav, main);

  const foot = el("footer", "suite-settings-foot");
  const resetBtn = el("button", "suite-button", "Reset to defaults");
  resetBtn.type = "button";
  const footNote = el("span", "suite-foot-note", "Changes apply as you make them");
  const doneBtn = el("button", "suite-button suite-button-primary", "Done");
  doneBtn.type = "button";
  foot.append(resetBtn, footNote, doneBtn);

  card.append(head, body, foot);
  root.append(scrim, card);

  const tabButtons = new Map();
  const pageNodes = new Map();

  for (const tab of TABS) {
    const button = el("button", "suite-settings-tab", tab.label);
    button.type = "button";
    button.id = `suiteSettingsTab-${tab.id}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-controls", `suiteSettingsPage-${tab.id}`);
    button.setAttribute("aria-selected", String(tab.id === activeTab));
    button.tabIndex = tab.id === activeTab ? 0 : -1;
    button.addEventListener("click", () => selectTab(tab.id));
    nav.append(button);
    tabButtons.set(tab.id, button);

    const page = el("section", "suite-settings-page");
    page.id = `suiteSettingsPage-${tab.id}`;
    page.setAttribute("role", "tabpanel");
    page.setAttribute("aria-labelledby", button.id);
    page.hidden = tab.id !== activeTab;
    pages.append(page);
    pageNodes.set(tab.id, page);
  }

  nav.addEventListener("keydown", (event) => {
    const keys = ["ArrowDown", "ArrowUp", "Home", "End"];
    if (!keys.includes(event.key)) return;
    event.preventDefault();
    const ids = TABS.map((tab) => tab.id);
    const at = ids.indexOf(activeTab);
    const next =
      event.key === "Home" ? 0
        : event.key === "End" ? ids.length - 1
          : event.key === "ArrowDown" ? (at + 1) % ids.length
            : (at - 1 + ids.length) % ids.length;
    selectTab(ids[next]);
    tabButtons.get(ids[next])?.focus();
  });

  function selectTab(id) {
    if (!pageNodes.has(id)) return;
    activeTab = id;
    for (const tab of TABS) {
      const on = tab.id === id;
      const button = tabButtons.get(tab.id);
      button.setAttribute("aria-selected", String(on));
      button.tabIndex = on ? 0 : -1;
      pageNodes.get(tab.id).hidden = !on;
    }
    pageTitle.textContent = TABS.find((tab) => tab.id === id)?.label || "Settings";
  }

  // ── Controls ──────────────────────────────────────────────────────────────

  function row(labelText, helpText, control) {
    const line = el("div", "suite-row");
    const labelBox = el("div", "suite-row-label");
    const label = el("span", "suite-label", labelText);
    labelBox.append(label);
    if (helpText) labelBox.append(el("small", "suite-help", helpText));
    const controlBox = el("div", "suite-row-control");
    if (control) controlBox.append(control);
    line.append(labelBox, controlBox);
    return line;
  }

  function valueRow(labelText, helpText, read) {
    const value = el("span", "suite-value", "");
    const line = row(labelText, helpText, value);
    refreshers.push(() => { value.textContent = safe(read, "\u2014") || "\u2014"; });
    return line;
  }

  function segmented(labelText, options, read, write) {
    const box = el("div", "suite-segmented");
    box.setAttribute("role", "radiogroup");
    box.setAttribute("aria-label", labelText);
    const buttons = options.map(([value, text]) => {
      const button = el("button", "suite-seg", text);
      button.type = "button";
      button.setAttribute("role", "radio");
      button.addEventListener("click", () => {
        safe(() => write(value), undefined);
        sync();
      });
      button.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
        event.preventDefault();
        const at = options.findIndex(([valueAt]) => valueAt === safe(read, options[0][0]));
        const delta = event.key === "ArrowLeft" || event.key === "ArrowUp" ? -1 : 1;
        const next = (at + delta + options.length) % options.length;
        const [valueNext] = options[next];
        safe(() => write(valueNext), undefined);
        sync();
        buttons[next]?.focus();
      });
      box.append(button);
      return button;
    });
    function sync() {
      const current = safe(read, options[0]?.[0]);
      options.forEach(([value], index) => {
        const on = value === current;
        buttons[index].setAttribute("aria-checked", String(on));
        buttons[index].tabIndex = on ? 0 : -1;
      });
    }
    refreshers.push(sync);
    return box;
  }

  function swatches(options, read, write) {
    const box = el("div", "suite-swatches");
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", "Accent");
    const buttons = options.map(({ name, value }) => {
      const button = el("button", "suite-swatch");
      button.type = "button";
      button.title = name;
      button.setAttribute("aria-label", name);
      button.style.setProperty("--swatch", value);
      button.addEventListener("click", () => {
        safe(() => write(value), undefined);
        sync();
      });
      box.append(button);
      return button;
    });
    function sync() {
      const current = String(safe(read, "")).toLowerCase();
      options.forEach(({ value }, index) => {
        buttons[index].setAttribute("aria-pressed", String(value.toLowerCase() === current));
      });
    }
    refreshers.push(sync);
    return box;
  }

  function textInput(labelText, read, write, placeholder) {
    const input = el("input", "suite-input");
    input.type = "text";
    input.maxLength = 255;
    input.autocomplete = "off";
    input.setAttribute("aria-label", labelText);
    if (placeholder) input.placeholder = placeholder;
    input.addEventListener("input", () => safe(() => write(input.value), undefined));
    refreshers.push(() => {
      if (document.activeElement !== input) input.value = String(safe(read, "") || "");
    });
    return input;
  }

  function select(options, read, write, labelText) {
    const box = el("select", "suite-select");
    box.setAttribute("aria-label", labelText);
    for (const [value, text] of options) {
      const option = el("option", "", text);
      option.value = value;
      box.append(option);
    }
    box.addEventListener("change", () => safe(() => write(box.value), undefined));
    refreshers.push(() => {
      const current = String(safe(read, box.value));
      if ([...box.options].some((option) => option.value === current)) box.value = current;
    });
    return box;
  }

  // ── Pages ─────────────────────────────────────────────────────────────────

  function generalPage() {
    const page = pageNodes.get("general");
    const theme = adapter.theme;
    if (theme) {
      page.append(row("Theme", null, segmented("Theme", theme.options || [
        ["auto", "System"], ["light", "Light"], ["dark", "Dark"],
      ], theme.get, theme.set)));
    }

    const locale = adapter.locale;
    if (locale && Array.isArray(locale.options) && locale.options.length > 1) {
      page.append(row("Language", "The language of this editor's own menus and labels.",
        select(locale.options, locale.get, locale.set, "Language")));
    }

    const accent = adapter.accent;
    if (accent && Array.isArray(accent.options) && accent.options.length) {
      page.append(row("Accent", null, swatches(accent.options, accent.get, accent.set)));
    }

    const identity = adapter.identity;
    if (identity) {
      page.append(row("Your name", identity.help || "Shown on the comments you make.",
        textInput("Your name", identity.get, identity.set, "You")));
    }

    if (!page.childElementCount) {
      page.append(el("p", "suite-lede", "This editor has no preferences to set here."));
    }
  }

  function notePage(id, note) {
    const page = pageNodes.get(id);
    page.append(el("p", "suite-lede", note));
  }

  function savingPage() {
    const page = pageNodes.get("saving");
    const saving = adapter.saving;
    const toggle = el("input", "suite-switch");
    toggle.type = "checkbox";
    toggle.setAttribute("role", "switch");
    toggle.disabled = !saving?.enabled;
    toggle.checked = !!saving?.enabled;
    refreshers.push(() => {
      toggle.disabled = !saving?.enabled;
      toggle.checked = !!safe(() => saving?.enabled, false);
    });
    page.append(row(
      "Keep a local draft of unsaved work",
      saving?.note || "Kept in this browser for up to 24 hours, never uploaded.",
      toggle,
    ));
    if (saving?.destination) {
      page.append(valueRow("Where Save writes", null, () => saving.destination));
    }
  }

  function aiPage() {
    const page = pageNodes.get("ai");
    const status = el("p", "suite-lede", "");
    page.append(status);
    refreshers.push(() => {
      const configured = !!safe(() => adapter.ai?.configured?.(), false);
      status.textContent = configured
        ? "An AI provider is configured. Text is sent only to the service you named, and only when you ask the assistant for something."
        : "No AI provider is set up, so no text is sent anywhere. AI is off until you configure one.";
    });

    if (adapter.ai?.open) {
      const openBtn = el("button", "suite-button", "AI provider settings\u2026");
      openBtn.type = "button";
      // One dialog at a time: the provider form lives in the assistant dock, so
      // this closes Settings before showing it (the engines' own rule).
      openBtn.addEventListener("click", () => {
        close();
        safe(() => adapter.ai.open(), undefined);
      });
      page.append(row("AI provider", "The service the assistant may send your request to.",
        openBtn));
    }

    page.append(el("h4", "suite-section-title", "Add-ins"));
    page.append(el("p", "suite-lede",
      adapter.addins?.note || "No add-ins are installed. This editor does not load third-party add-ins."));
  }

  function aboutPage() {
    const page = pageNodes.get("about");
    page.append(valueRow("Engine", null, () => adapter.engine || "This editor"));
    page.append(valueRow("Engine version", null, () => adapter.version || buildVersion || "dev"));
    page.append(valueRow("Licence", null, () => "Apache-2.0"));
    page.append(valueRow("Rendering", null, () => "Local, on this device"));
    if (adapter.links?.length) {
      const links = el("div", "suite-links");
      for (const [label, href] of adapter.links) {
        const anchor = el("a", "", label);
        anchor.href = href;
        anchor.target = "_blank";
        anchor.rel = "noreferrer noopener";
        links.append(anchor);
      }
      page.append(row("Links", null, links));
    }
  }

  generalPage();
  notePage("proofing", adapter.proofing?.note
    || "This editor does not check spelling or grammar.");
  notePage("autocorrect", adapter.autocorrect?.note
    || "This editor does not replace text as you type.");
  savingPage();
  aiPage();
  aboutPage();

  const canReset = !!(adapter.theme || adapter.accent || adapter.locale || adapter.identity);
  resetBtn.hidden = !canReset;
  resetBtn.addEventListener("click", () => {
    safe(() => adapter.theme?.set("auto"), undefined);
    const firstAccent = adapter.accent?.options?.[0]?.value;
    if (firstAccent) safe(() => adapter.accent.set(firstAccent), undefined);
    safe(() => adapter.locale?.set("en-US"), undefined);
    if (adapter.identity) safe(() => adapter.identity.set(""), undefined);
    refresh();
  });

  // ── Open, close, refresh ──────────────────────────────────────────────────

  function refresh() {
    for (const reread of refreshers) safe(reread, undefined);
  }

  function open(tabId) {
    lastFocus = document.activeElement;
    refresh();
    root.hidden = false;
    selectTab(TABS.some((tab) => tab.id === tabId) ? tabId : activeTab);
    requestAnimationFrame(() => {
      const page = pageNodes.get(activeTab);
      const first = page?.querySelector("button, input, select, a[href]");
      (first || closeBtn).focus({ preventScroll: true });
    });
  }

  function close() {
    if (root.hidden) return;
    root.hidden = true;
    if (lastFocus && typeof lastFocus.focus === "function") {
      lastFocus.focus({ preventScroll: true });
    }
    lastFocus = null;
  }

  closeBtn.addEventListener("click", close);
  doneBtn.addEventListener("click", close);
  scrim.addEventListener("click", close);

  root.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close();
      return;
    }
    if (event.key !== "Tab") return;
    const focusable = [...card.querySelectorAll(
      'button, input, select, textarea, a[href], [tabindex]:not([tabindex="-1"])',
    )].filter((node) => !node.disabled && node.offsetParent !== null);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  document.body.append(root);

  const api = {
    open,
    close,
    get isOpen() { return !root.hidden; },
  };
  globalThis.__suiteSettings = api;
  return api;
}
