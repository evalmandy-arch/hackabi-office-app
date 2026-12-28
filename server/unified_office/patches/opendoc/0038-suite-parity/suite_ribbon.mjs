/**
 * The Suite ribbon renderer, shared in shape with Present and Sheets.
 *
 * Present's `webapp/ribbon.js` and OpenCalc's are the same shell: a model of
 * tabs and groups, a group renderer that paints real controls in rows, an
 * adaptive `fit()` that folds a group only when the band runs out of room, and
 * CSS shared verbatim between the two editors. OpenDoc had none of that. Its
 * Home tab was a patch that painted every group in its folded form, at every
 * width, with wrapped labels and a caption row the CSS hid.
 *
 * This is that shell, cut down to the renderer: no command registry, no
 * editor-specific state. Every control dispatches through the `dispatch(id)`
 * callback the host supplies, so OpenDoc's own handlers and icons remain the
 * single source of truth. Porting a future fix here fixes all three editors.
 */
const SVG_NS = 'http://www.w3.org/2000/svg';

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

function icon(name, size) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', 'rb-ico');
  svg.setAttribute('viewBox', '0 0 20 20');
  svg.setAttribute('width', String(size));
  svg.setAttribute('height', String(size));
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(SVG_NS, 'use');
  // Names arrive either bare (`image_add`) or as a Doc href (`#fi-image_add`).
  use.setAttribute('href', `#fi-${String(name).replace(/^#/, '').replace(/^fi-/, '')}`);
  svg.appendChild(use);
  return svg;
}

const caret = () => {
  const el = icon('chevron_down', 10);
  el.classList.add('rb-caret');
  return el;
};

/** "Bold (Ctrl+B)" -> "Bold". */
const shortLabel = (s) => s.replace(/\s*\(.*\)\s*$/, '');

let openPop = null;

// The engine's real controls are hidden behind visible ribbon proxies. Engine
// popovers are anchored to the original control, whose rect is empty, so they
// used to land in the window's top-left corner. Register the proxy here and let
// the popover manager measure that instead.
const proxyAnchors = new WeakMap();

/** Remember the visible stand-in for a hidden engine control. */
export function registerSuiteRibbonAnchor(original, proxy) {
  if (original && proxy) proxyAnchors.set(original, proxy);
}

/** The control a person actually pressed, when the ribbon replaced the original. */
export function suiteRibbonAnchorFor(original) {
  return original ? proxyAnchors.get(original) ?? null : null;
}

function closePop() {
  if (!openPop) return;
  const { el, owner, items, group, restore } = openPop;
  openPop = null;
  el.remove();
  owner.setAttribute('aria-expanded', 'false');
  group.classList.remove('rb-fold-open');
  restore(items);
}

function place(el, anchor) {
  const r = anchor.getBoundingClientRect();
  el.style.left = '0px';
  el.style.top = '0px';
  const width = el.offsetWidth;
  const height = el.offsetHeight;
  const phone = window.matchMedia('(max-width: 600px)').matches;
  let left = phone
    ? Math.max(4, Math.round((window.innerWidth - width) / 2))
    : r.left;
  if (left + width > window.innerWidth - 4) left = Math.max(4, window.innerWidth - 4 - width);
  let top = r.bottom + 2;
  if (top + height > window.innerHeight - 4) {
    top = r.top - 2 - height >= 4 ? r.top - 2 - height : Math.max(4, window.innerHeight - 4 - height);
  }
  el.style.left = `${Math.max(4, left)}px`;
  el.style.top = `${top}px`;
}

function openPopover(owner, items, group, restore) {
  closePop();
  const el = h('div', 'popmenu suite-ribbon-pop');
  el.setAttribute('role', 'menu');
  el.appendChild(items);
  document.body.appendChild(el);
  place(el, owner);
  owner.setAttribute('aria-expanded', 'true');
  group.classList.add('rb-fold-open');
  openPop = { el, owner, items, group, restore };
  el.querySelector('button:not(:disabled)')?.focus({ preventScroll: true });
}

function originalIcon(original, fallback) {
  const href = original?.querySelector('use')?.getAttribute('href');
  return href || fallback || 'more_horizontal';
}

function control(item, dispatch) {
  const original = document.getElementById(item.id);
  const large = item.kind === 'large';
  const button = h('button', `rb-btn rb-${large ? 'l' : 's'}`);
  button.type = 'button';
  button.dataset.cmd = item.id;
  button.title = item.label;
  button.setAttribute('aria-label', shortLabel(item.label));
  button.appendChild(icon(item.icon || originalIcon(original), large ? 24 : 16));
  if (large || item.text) {
    button.appendChild(h('span', 'rb-label', shortLabel(item.label)));
  }
  if (item.text) button.classList.add('rb-text');
  button.addEventListener('click', (event) => {
    event.stopPropagation();
    dispatch(item.id, button);
  });
  button.disabled = !!original?.disabled;
  registerSuiteRibbonAnchor(original, button);
  return button;
}

function combo(item, dispatch) {
  const original = document.getElementById(item.id);
  const wrap = h('div', 'rb-combo');
  wrap.style.width = `${item.width || 96}px`;
  // Some Doc combos are real inputs with their own listeners (font size). A
  // proxy button cannot focus a display:none input, so show a live input that
  // writes through and forwards the same events to the engine's control.
  if (item.input) {
    const input = h('input', 'rb-combo-input');
    input.type = 'number';
    input.min = '1';
    input.max = '1638';
    input.step = '0.5';
    input.setAttribute('aria-label', item.label);
    input.title = item.label;
    input.placeholder = original?.placeholder || 'Size';
    input.value = original?.value || '';
    const forward = (type) => () => {
      if (original) {
        original.value = input.value;
        original.dispatchEvent(new Event(type, { bubbles: true }));
      }
    };
    input.addEventListener('input', forward('input'));
    input.addEventListener('change', forward('change'));
    input.disabled = !!original?.disabled;
    registerSuiteRibbonAnchor(original, input);
    wrap.appendChild(input);
    return wrap;
  }
  const button = h('button', 'rb-combo-btn');
  button.type = 'button';
  button.dataset.cmd = item.id;
  button.title = item.label;
  button.setAttribute('aria-label', item.label);
  button.setAttribute('aria-haspopup', 'listbox');
  const value = h('span', 'rb-combo-val', item.value ? item.value(original) : '');
  button.append(value, caret());
  button.addEventListener('click', (event) => {
    event.stopPropagation();
    dispatch(item.id, button);
  });
  button.disabled = !!original?.disabled;
  registerSuiteRibbonAnchor(original, button);
  wrap.appendChild(button);
  wrap.dataset.comboValue = item.id;
  wrap._valueOf = item.value;
  return wrap;
}

function rows(items, dispatch) {
  const column = h('div', 'rb-rows');
  column.dataset.rows = String(items.length);
  for (const row of items) {
    const line = h('div', 'rb-row');
    for (const item of row) line.appendChild(render(item, dispatch));
    column.appendChild(line);
  }
  return column;
}

function render(item, dispatch) {
  if (Array.isArray(item)) return rows(item, dispatch);
  return item.kind === 'combo' ? combo(item, dispatch) : control(item, dispatch);
}

function group(spec, dispatch) {
  const root = h('div', 'rb-group sr-group');
  root.setAttribute('role', 'group');
  root.setAttribute('aria-label', spec.label);
  root.dataset.fold = String(spec.fold ?? 99);

  const items = h('div', 'rb-items sr-items');
  for (const item of spec.items) items.appendChild(render(item, dispatch));

  const caption = h('div', 'rb-cap sr-cap');
  caption.appendChild(h('span', 'rb-cap-text', spec.label));

  const folded = h('button', 'rb-btn rb-l rb-folded sr-fold');
  folded.type = 'button';
  folded.title = spec.label;
  folded.setAttribute('aria-label', spec.label);
  folded.setAttribute('aria-haspopup', 'true');
  folded.setAttribute('aria-expanded', 'false');
  folded.append(icon(spec.icon || 'more_horizontal', 24), h('span', 'rb-label', spec.label), caret());
  folded.addEventListener('click', (event) => {
    event.stopPropagation();
    if (openPop && openPop.owner === folded) {
      closePop();
      return;
    }
    openPopover(folded, items, root, (moved) => root.insertBefore(moved, caption));
  });
  root.append(folded, items, caption);
  return root;
}

/**
 * Present's fit(): unfold everything, then fold the lowest-ranked groups until
 * the band fits, then open again whichever now fit. A fold is a width
 * decision, not a permanent state — this is the part the old Doc ribbon
 * omitted, and why it sat collapsed on a 1200px window.
 */
function fit(host) {
  if (!host) return;
  // A resize can fold the group whose items a popover is holding. Close it
  // first so the items go back into the group and aria-expanded stays honest —
  // but NEVER while a live control inside the popover has focus: typing a font
  // size fires document input/change -> refit -> fit, and closing there used to
  // kill the field mid-entry before its `change` could apply the size.
  if (openPop && document.activeElement && openPop.el.contains(document.activeElement)) return;
  closePop();
  for (const g of host.querySelectorAll('.rb-group.is-folded')) g.classList.remove('is-folded');
  const groups = [...host.querySelectorAll('.rb-group')].sort((a, b) => Number(a.dataset.fold) - Number(b.dataset.fold));
  const over = () => host.scrollWidth > host.clientWidth + 1;
  for (const g of groups) {
    if (!over()) break;
    g.classList.add('is-folded');
  }
  for (const g of groups.filter((el) => el.classList.contains('is-folded')).reverse()) {
    g.classList.remove('is-folded');
    if (over()) g.classList.add('is-folded');
  }
}

/** Keep control state honest: the engine owns disabled and pressed states. */
function refresh(host) {
  for (const button of host.querySelectorAll('button[data-cmd]')) {
    const original = document.getElementById(button.dataset.cmd);
    if (!original) continue;
    if (button.disabled !== !!original.disabled) button.disabled = !!original.disabled;
    const pressed = original.getAttribute('aria-pressed');
    if (pressed != null) button.setAttribute('aria-pressed', pressed);
    if (original.title) button.title = original.title;
  }
  // A live size input has no data-combo-value; sync it on refresh so it enables
  // and shows the current size the moment the engine loads a document.
  for (const input of host.querySelectorAll('.rb-combo-input')) {
    const original = document.getElementById('fontSize');
    if (!original) continue;
    input.disabled = !!original.disabled;
    if (document.activeElement !== input && input.value !== original.value) input.value = original.value;
  }
  for (const wrap of host.querySelectorAll('[data-combo-value]')) {
    const original = document.getElementById(wrap.dataset.comboValue);
    if (!original) continue;
    const value = wrap.querySelector('.rb-combo-val');
    const input = wrap.querySelector('.rb-combo-input');
    // A font-name trigger is a button with its face in `title`; a font-size
    // control is an input with its value in `value`. Use the model's reader.
    const next = wrap._valueOf ? wrap._valueOf(original) : original.value;
    if (value && value.textContent !== String(next ?? '')) value.textContent = String(next ?? '');
    if (input && document.activeElement !== input && input.value !== original.value) input.value = original.value;
  }
}

/**
 * @param {{panel: Element, groups: Array, dispatch: (id:string, button:HTMLButtonElement)=>void}} spec
 * @returns {{fit: ()=>void, refresh: ()=>void}}
 */
export function installSuiteRibbon({ panel, groups, dispatch }) {
  // The boot re-enters this path more than once in a hosted frame. Installing
  // twice would add a second full set of groups, squeeze every copy into a
  // narrow flex slot and make fit() fold everything. One panel, one ribbon.
  if (panel.dataset.suiteRibbon === '1') return { fit() {}, refresh() {} };
  panel.dataset.suiteRibbon = '1';
  for (const old of panel.querySelectorAll(':scope > .suite-ribbon-groups')) old.remove();
  const host = h('div', 'suite-ribbon-groups');
  for (const spec of groups) host.appendChild(group(spec, dispatch));
  panel.classList.add('suite-ribbon', 'rb-labels-full', 'rb-labels-captions');
  panel.prepend(host);

  const fitNow = () => fit(host);
  const refreshNow = () => refresh(host);
  refreshNow();
  fitNow();

  // The panel is invisible while the boot splash and File page are up, so a
  // first fit measures zero. Refit when the engine becomes ready and when the
  // document lands, then on every real resize.
  let queued = false;
  const refit = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; refreshNow(); fitNow(); });
  };
  window.addEventListener('resize', refit, { passive: true });
  document.addEventListener('input', refit, { passive: true });
  document.addEventListener('change', refit, { passive: true });
  new MutationObserver(refit).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
  if (window.ResizeObserver) new ResizeObserver(refit).observe(panel);
  requestAnimationFrame(refit);
  setTimeout(refit, 400);
  setTimeout(refit, 1500);

  document.addEventListener('click', (event) => {
    if (openPop && !event.target.closest('.suite-ribbon-pop') && !event.target.closest('.sr-fold')) closePop();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && openPop) { closePop(); event.stopPropagation(); }
  });

  return { fit: fitNow, refresh: refreshNow };
}
