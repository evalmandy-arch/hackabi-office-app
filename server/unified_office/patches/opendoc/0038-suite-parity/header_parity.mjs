/**
 * Header parity: Writer's chrome above the ribbon conformed to OpenPresent
 * (Slides) — centred "Search (Alt+Q)" command field in the title row and the
 * Slides right-end control cluster (Comments, Editing ▾, Share) in the tab row.
 *
 * The Share button keeps its id `#shareBtn` so `enterprise_share.mjs` opens the
 * Suite Drive permission dialog with the same handler on every editor.
 */
const $ = (s, r = document) => r.querySelector(s);

function svgIcon(name, size = 16) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'rb-ico');
  svg.setAttribute('viewBox', '0 0 20 20');
  svg.setAttribute('width', String(size));
  svg.setAttribute('height', String(size));
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#fi-${name}`);
  svg.appendChild(use);
  return svg;
}

/* ── Slides' Search (Alt+Q) ──────────────────────────────────────────────── */

let results = null;

function closeResults() {
  results?.remove();
  results = null;
}

function commandIndex() {
  const seen = new Map();
  for (const el of document.querySelectorAll('.ribbon-panel button[data-command], .ribbon-panel button[title], #appMenuBar button')) {
    const label = (el.getAttribute('aria-label') || el.title || el.textContent || '').trim();
    if (!label || label.length < 3) continue;
    const key = label.toLowerCase();
    if (!seen.has(key)) seen.set(key, { label, el });
  }
  return [...seen.values()];
}

function showResults(input) {
  closeResults();
  const q = input.value.trim().toLowerCase();
  if (!q) return;
  const words = q.split(/\s+/);
  const hits = commandIndex()
    .filter((c) => words.every((w) => c.label.toLowerCase().includes(w) || (c.el.dataset.command || '').includes(w)))
    .slice(0, 8);

  results = document.createElement('div');
  results.className = 'rb-pop suite-search-results';
  results.setAttribute('role', 'menu');
  if (!hits.length) {
    const empty = document.createElement('div');
    empty.className = 'rb-pop-empty';
    empty.textContent = 'No matching commands';
    results.appendChild(empty);
  }
  for (const hit of hits) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'rb-pop-item';
    b.setAttribute('role', 'menuitem');
    b.textContent = hit.label;
    b.disabled = !!hit.el.disabled;
    b.addEventListener('mousedown', (e) => e.preventDefault());
    b.addEventListener('click', (e) => {
      e.stopPropagation();
      closeResults();
      input.value = '';
      if (!hit.el.disabled) hit.el.click();
    });
    results.appendChild(b);
  }
  document.body.appendChild(results);
  const r = input.closest('.rb-search').getBoundingClientRect();
  results.style.left = `${Math.max(4, Math.min(r.left, innerWidth - results.offsetWidth - 4))}px`;
  results.style.top = `${r.bottom + 4}px`;
}

function installSearch() {
  if ($('#suiteHeaderSearch')) return;
  const titleRow = $('.document-title-row');
  if (!titleRow) return;
  const search = document.createElement('div');
  search.className = 'rb-search';
  const input = document.createElement('input');
  input.id = 'suiteHeaderSearch';
  input.type = 'search';
  input.className = 'rb-search-input';
  input.placeholder = 'Search (Alt+Q)';
  input.setAttribute('aria-label', 'Search commands');
  search.append(svgIcon('search', 16), input);
  titleRow.appendChild(search);

  input.addEventListener('input', () => showResults(input));
  input.addEventListener('keydown', (e) => {
    e.stopPropagation();
    if (e.key === 'Enter') { e.preventDefault(); results?.querySelector('.rb-pop-item:not(:disabled)')?.click(); }
    else if (e.key === 'Escape') { e.preventDefault(); closeResults(); input.value = ''; input.blur(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); results?.querySelector('.rb-pop-item')?.focus(); }
  });
  document.addEventListener('keydown', (e) => {
    if (e.altKey && (e.key === 'q' || e.key === 'Q' || e.code === 'KeyQ')) {
      e.preventDefault();
      e.stopPropagation();
      input.focus();
    }
  }, true);
  document.addEventListener('pointerdown', (e) => {
    if (results && !results.contains(e.target) && !search.contains(e.target)) closeResults();
  }, true);
}

/* ── Slides' right-end cluster (Comments, Editing ▾, Share) ──────────────── */

function installEndControls() {
  const app = $('.controls-app');
  if (!app) return;

  // Comments — Slides' first button in `.rb-tabs-end`.
  let comments = $('#suiteCommentsBtn');
  if (!comments) {
    comments = document.createElement('button');
    comments.id = 'suiteCommentsBtn';
    comments.type = 'button';
    comments.className = 'rb-end-btn suite-comments-btn';
    comments.setAttribute('aria-label', 'Comments');
    comments.title = 'Comments';
    comments.append(svgIcon('comment', 16));
    const label = document.createElement('span');
    label.className = 'rb-end-label';
    label.textContent = 'Comments';
    comments.appendChild(label);
    comments.addEventListener('click', () => {
      const target = $('#showCommentsBtn') || $('#commentsBtn') ||
        [...document.querySelectorAll('button[data-command]')].find((b) => /show-comments|comments/i.test(b.dataset.command));
      if (target) target.click();
    });
    app.prepend(comments);
  }

  // Editing mode: Slides' `.rb-end-btn.rb-mode` (icon + label + caret).
  const mode = $('#headerModeBtn');
  if (mode && mode.dataset.suiteCaret !== '1') {
    mode.dataset.suiteCaret = '1';
    mode.classList.add('rb-end-btn', 'rb-mode');
    for (const old of mode.querySelectorAll('.header-mode-caret, .rb-caret')) old.remove();
    const caret = document.createElement('span');
    caret.className = 'ms header-mode-caret';
    caret.setAttribute('aria-hidden', 'true');
    caret.textContent = 'arrow_drop_down';
    mode.appendChild(caret);
  }

  // Share: move Writer's existing primary button into the tab row right and
  // restyle it to Slides' neutral 30px outline button.
  const share = $('#shareBtn');
  if (share) {
    share.classList.remove('btn', 'btn-primary');
    share.classList.add('rb-end-btn', 'rb-share');
    const ico = share.querySelector('.ms');
    if (ico) ico.textContent = 'person_add';
    const label = share.querySelector('.share-label') || document.createElement('span');
    label.className = 'share-label';
    label.textContent = 'Share';
    if (!label.parentNode) share.appendChild(label);
    share.hidden = false;
    if (share.parentElement !== app) app.appendChild(share);
  }

  // Writer's Compact/Ribbon switch and settings are not in Slides' header;
  // Ribbon Display Options (the collapse menu) owns the layout choice now.
  for (const sel of ['.chrome-mode', '#propertiesBtn', '#settingsBtn']) {
    const el = $(sel);
    if (el) el.hidden = true;
  }
}

function sync() {
  installSearch();
  installEndControls();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', sync);
else sync();
setTimeout(sync, 400);
setTimeout(sync, 1500);
