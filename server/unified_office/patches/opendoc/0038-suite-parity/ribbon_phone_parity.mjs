/**
 * Slides phone-ribbon parity for Writer (0038 suite parity, additive layer).
 *
 * Four user-observed gaps against OpenPresent at 390px, all closed without
 * cloning or replacing any engine control:
 *
 *   1. Insert Table's canvas becomes Slides' "Insert Table" modal (title,
 *      "N × M Table" above a 10x8 highlighted grid, Columns/Rows + Insert),
 *      reusing OpenDoc's real `#insertTableMenu` and `#tableInsertDialog`.
 *   2. The ribbon collapse control opens Slides' four-choice Ribbon Display
 *      Options menu (Always show Ribbon / Show tabs only / Classic ribbon /
 *      Simplified ribbon) with peek and simplified states.
 *   3. Upstream's `updateRibbonOverflow()` no longer exiles unpinned groups to
 *      the `⋯` menu on phones: every group stays in its band, which scrolls
 *      sideways (swipe) to all tools, as in OpenPresent.
 *   4. Folded-group popovers carry the group name and visible chip labels,
 *      with a minimum width that lays out more than one tool per row.
 *
 * Active only at <=600px in `body.phone-mode`; everything is restored on exit.
 */
const MQ = window.matchMedia('(max-width: 600px)');
const DISPLAY_KEY = 'suite.ribbonDisplay';
const LAYOUT_KEY = 'suite.ribbonLayout';

const $ = (sel, root = document) => root.querySelector(sel);
const phoneOn = () => MQ.matches && document.body.classList.contains('phone-mode');
const ribbon = () => $('.ribbon');

let displayMenu = null;
let tableWrap = null;
let tableParent = null;
let lastSize = { r: 1, c: 1 };

/* ── 1. Slides' Ribbon Display Options ──────────────────────────────────── */

const tabsOnly = () => !!ribbon()?.classList.contains('suite-tabs-only');
const simplified = () => !!ribbon()?.classList.contains('suite-ribbon-simplified');

function closeDisplayMenu() {
  displayMenu?.remove();
  displayMenu = null;
  $('#ribbonViewToggle')?.setAttribute('aria-expanded', 'false');
}

function setDisplay(value) {
  const r = ribbon();
  if (!r) return;
  r.classList.toggle('suite-tabs-only', value === 'tabs');
  r.classList.remove('suite-peek');
  try { localStorage.setItem(DISPLAY_KEY, value); } catch { /* private mode */ }
  closeDisplayMenu();
  placeToggle();
  window.dispatchEvent(new Event('resize'));
}

function setLayout(value) {
  const r = ribbon();
  if (!r) return;
  r.classList.toggle('suite-ribbon-simplified', value === 'simplified');
  try { localStorage.setItem(LAYOUT_KEY, value); } catch { /* private mode */ }
  closeDisplayMenu();
  window.dispatchEvent(new Event('resize'));
}

function openDisplayMenu(anchor) {
  closeDisplayMenu();
  const pop = document.createElement('div');
  pop.className = 'suite-display-pop';
  pop.setAttribute('role', 'menu');
  pop.setAttribute('aria-label', 'Ribbon Display Options');
  const items = [
    ['Always show Ribbon', !tabsOnly(), () => setDisplay('always')],
    ['Show tabs only', tabsOnly(), () => setDisplay('tabs')],
    null,
    ['Classic ribbon', !simplified(), () => setLayout('classic')],
    ['Simplified ribbon', simplified(), () => setLayout('simplified')],
  ];
  for (const item of items) {
    if (!item) {
      const sep = document.createElement('div');
      sep.className = 'suite-display-sep';
      pop.appendChild(sep);
      continue;
    }
    const [label, checked, pick] = item;
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'suite-display-item';
    b.setAttribute('role', 'menuitemradio');
    b.setAttribute('aria-checked', checked ? 'true' : 'false');
    b.textContent = label;
    b.addEventListener('click', (e) => { e.stopPropagation(); pick(); });
    pop.appendChild(b);
  }
  document.body.appendChild(pop);
  const r = anchor.getBoundingClientRect();
  const w = pop.offsetWidth;
  const h = pop.offsetHeight;
  pop.style.left = `${Math.max(4, Math.min(r.right - w, innerWidth - w - 4))}px`;
  pop.style.top = `${r.bottom + 6 + h <= innerHeight - 4 ? r.bottom + 6 : Math.max(4, r.top - h - 6)}px`;
  anchor.setAttribute('aria-expanded', 'true');
  displayMenu = pop;
  setTimeout(() => document.addEventListener('pointerdown', onDisplayOutside, true), 0);
}

function onDisplayOutside(e) {
  if (displayMenu && !displayMenu.contains(e.target) && !e.target.closest?.('#ribbonViewToggle')) {
    closeDisplayMenu();
  }
}

/**
 * Slides' `.rb-layout`: bottom-right of the band while the band is shown, and
 * still visible at the right end of the tab strip when "Show tabs only" hides
 * the band (so the ribbon can always be restored). Solid Fluent SVG chevron,
 * matching Slides' icon weight, replacing Writer's faint Material glyph.
 */
function placeToggle() {
  const r = ribbon();
  const t = $('#ribbonViewToggle');
  if (!r || !t) return;
  const nav = $('.ribbon-nav');
  const collapsed = tabsOnly();
  const parent = collapsed && nav ? nav : r;
  if (t.parentElement !== parent) parent.appendChild(t);
  const glyph = collapsed ? 'chevron_up' : 'chevron_down';
  let ico = t.querySelector('svg.rb-ico');
  if (!ico) {
    ico = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    ico.setAttribute('class', 'rb-ico');
    ico.setAttribute('viewBox', '0 0 20 20');
    ico.setAttribute('width', '14');
    ico.setAttribute('height', '14');
    ico.setAttribute('aria-hidden', 'true');
    const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
    ico.appendChild(use);
    t.replaceChildren(ico);
  }
  ico.querySelector('use')?.setAttribute('href', `#fi-${glyph}`);
  t.title = 'Ribbon Display Options (Ctrl+F1 to show or hide the ribbon)';
  t.setAttribute('aria-label', 'Ribbon Display Options');
  t.setAttribute('aria-haspopup', 'true');
}

/** Capture-phase override of the upstream single-collapse click (Slides parity). */
document.addEventListener('click', (e) => {
  const t = e.target.closest?.('#ribbonViewToggle');
  if (t) {
    e.preventDefault();
    e.stopImmediatePropagation();
    if (displayMenu) closeDisplayMenu();
    else openDisplayMenu(t);
    return;
  }
  if (displayMenu && !displayMenu.contains(e.target)) closeDisplayMenu();
}, true);

/** Slides' tabs-only peek: tap a tab to peek, tap it again to hide. */
document.addEventListener('click', (e) => {
  if (!tabsOnly()) return;
  const tab = e.target.closest?.('.ribbon-tab');
  if (!tab || tab.disabled) return;
  const wasOn = tab.classList.contains('is-on');
  const wasPeek = ribbon()?.classList.contains('suite-peek');
  requestAnimationFrame(() => ribbon()?.classList.toggle('suite-peek', !(wasOn && wasPeek)));
}, true);

document.addEventListener('dblclick', (e) => {
  if (e.target.closest?.('.ribbon-tab')) {
    setDisplay(tabsOnly() ? 'always' : 'tabs');
  }
}, true);

document.addEventListener('keydown', (e) => {
  if (e.key === 'F1' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    setDisplay(tabsOnly() ? 'always' : 'tabs');
  } else if (e.key === 'Escape' && displayMenu) {
    closeDisplayMenu();
  }
}, true);

/* ── 2. Slides' Insert Table modal around OpenDoc's real grid picker ────── */

function tableLabel(text) {
  const label = $('#gridLabel');
  if (label) label.textContent = text;
}

function markGrid(r, c) {
  lastSize = { r, c };
  for (const cell of document.querySelectorAll('#gridPicker .gc')) {
    cell.classList.toggle('on', Number(cell.dataset.r) <= r && Number(cell.dataset.c) <= c);
  }
  tableLabel(`${c} × ${r} Table`);
}

function highlightFrom(target) {
  const cell = target?.closest?.('#gridPicker .gc');
  if (cell) markGrid(Number(cell.dataset.r), Number(cell.dataset.c));
}

function closeTableModal() {
  const menu = document.getElementById('insertTableMenu');
  if (!tableWrap || !menu) return;
  const wrap = tableWrap;
  tableWrap = null;
  if (tableParent) tableParent.appendChild(menu);
  wrap.remove();
}

function openTableModal() {
  const menu = document.getElementById('insertTableMenu');
  if (!menu || tableWrap) return;
  tableParent = menu.parentElement;
  const wrap = document.createElement('div');
  wrap.className = 'suite-table-modal';
  wrap.innerHTML = `
    <div class="suite-table-backdrop"></div>
    <section class="suite-table-card" role="dialog" aria-modal="true" aria-label="Insert Table">
      <header class="suite-table-head">
        <h2>Insert Table</h2>
        <button type="button" class="suite-table-close" aria-label="Close">
          <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><use href="#fi-dismiss"></use></svg>
        </button>
      </header>
      <footer class="suite-table-foot">
        <label class="suite-table-field">Columns<input class="suite-table-cols" type="number" min="1" max="20" step="1" value="5" inputmode="numeric" aria-label="Number of columns" /></label>
        <label class="suite-table-field">Rows<input class="suite-table-rows" type="number" min="1" max="50" step="1" value="2" inputmode="numeric" aria-label="Number of rows" /></label>
        <button type="button" class="suite-table-insert">Insert</button>
      </footer>
    </section>`;
  document.body.appendChild(wrap);
  wrap.querySelector('.suite-table-card').insertBefore(menu, wrap.querySelector('.suite-table-foot'));
  tableWrap = wrap;

  // Slides opens with 1 × 1 highlighted, and keeps the last hovered rectangle.
  markGrid(1, 1);
  const picker = $('#gridPicker');
  picker?.addEventListener('pointermove', (e) => highlightFrom(e.target));
  picker?.addEventListener('focusin', (e) => highlightFrom(e.target));
  picker?.addEventListener('click', (e) => highlightFrom(e.target));
  picker?.addEventListener('pointerleave', () => markGrid(lastSize.r, lastSize.c));

  const dismiss = () => {
    window.__suitePhoneClosePop?.();
    menu.hidden = true;
  };
  wrap.querySelector('.suite-table-close').addEventListener('click', dismiss);
  wrap.querySelector('.suite-table-backdrop').addEventListener('click', dismiss);

  const cols = wrap.querySelector('.suite-table-cols');
  const rows = wrap.querySelector('.suite-table-rows');
  wrap.querySelector('.suite-table-insert').addEventListener('click', () => {
    const c = Math.max(1, Math.min(20, parseInt(cols.value, 10) || 5));
    const r = Math.max(1, Math.min(50, parseInt(rows.value, 10) || 2));
    const dialog = document.getElementById('tableInsertDialog');
    if (dialog) {
      const ci = dialog.querySelector('#tableInsertColumns');
      const ri = dialog.querySelector('#tableInsertRows');
      if (ci) ci.value = String(c);
      if (ri) ri.value = String(r);
      dialog.querySelector('[data-dialog-apply]')?.click();
    }
    dismiss();
  });

  // Close the Insert ▸ Table folded-group popover so it doesn't overlap the modal.
  window.__suitePhoneClosePop?.();
  setTimeout(() => wrap.querySelector('.suite-table-cols')?.focus({ preventScroll: true }), 60);
}

function watchTableMenu() {
  const menu = document.getElementById('insertTableMenu');
  if (!menu) return;
  new MutationObserver(() => {
    if (!phoneOn()) { closeTableModal(); return; }
    if (menu.hidden) closeTableModal();
    else openTableModal();
  }).observe(menu, { attributes: true, attributeFilter: ['hidden'] });
}

/* ── 3. Stop the phone overflow exile / restore resize loop ──────────────── */

/**
 * Upstream `updateRibbonOverflow()` runs from a ResizeObserver on `.ribbon-body`
 * (and on font/scale changes). On a phone, visualViewport height changes during
 * a touch scroll fire that observer repeatedly; each pass moves unpinned groups
 * into `#ribbonOverflowMenu` and back out again, so the DOM thrashes and native
 * scrolling stalls after a line or paragraph.
 *
 * Slides keeps every group in the band and lets it scroll sideways. Refuse the
 * exile at its single DOM boundary: `updateRibbonOverflow` still measures, but
 * no `.rgroup` ever leaves its home panel, so no mutation loop can start.
 */
function guardOverflow() {
  const menu = document.getElementById('ribbonOverflowMenu');
  if (!menu || menu.dataset.phoneGuarded === '1') return;
  menu.dataset.phoneGuarded = '1';
  const append = menu.appendChild.bind(menu);
  menu.appendChild = (node) => (phoneOn() ? node : append(node));
}

/* ── 4. Boot / teardown ─────────────────────────────────────────────────── */

function sync() {
  guardOverflow();
  const r = ribbon();
  if (r) {
    let d = 'always', l = 'classic';
    try { d = localStorage.getItem(DISPLAY_KEY) || 'always'; l = localStorage.getItem(LAYOUT_KEY) || 'classic'; } catch { /* */ }
    r.classList.remove('is-collapsed');
    r.classList.toggle('suite-tabs-only', d === 'tabs');
    r.classList.toggle('suite-ribbon-simplified', l === 'simplified');
  }
  placeToggle();
  if (!phoneOn()) closeTableModal();
}

const obs = new MutationObserver(() => placeToggle());
obs.observe(document.body, { attributes: true, attributeFilter: ['class'] });
MQ.addEventListener('change', sync);
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', sync);
else sync();
setTimeout(sync, 300);
setTimeout(sync, 1200);
watchTableMenu();
