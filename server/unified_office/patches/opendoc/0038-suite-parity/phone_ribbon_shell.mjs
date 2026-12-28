/**
 * Phone folded-group shell for OpenDoc's native ribbon panels (mobile parity
 * with OpenPresent/OpenCalc). At <=600px every native .rgroup becomes a
 * 42-55x72px folded tile; tapping it opens a .suite-ribbon-pop containing the
 * group's REAL controls (moved, never cloned, so their listeners stay bound).
 * Restores everything when the viewport grows past 600px. No tool is hidden or
 * dropped: every control present on desktop is present on mobile.
 */
const MQ = window.matchMedia('(max-width: 600px)');
const done = new WeakMap(); // group -> { holder, tile }
let open = null;

function closePop() {
  if (!open) return;
  const { pop, items, holder, tile } = open;
  while (items.firstChild) holder.appendChild(items.firstChild);
  pop.remove();
  tile.setAttribute('aria-expanded', 'false');
  open = null;
  document.removeEventListener('pointerdown', onOutside, true);
}
window.__suitePhoneClosePop = closePop;
function onOutside(e) {
  if (open && !open.pop.contains(e.target) && !open.tile.contains(e.target)) closePop();
}

function iconText(group) {
  const g = group.querySelector('.rgroup-ctl .ms, .rgroup-ctl svg, button .ms, button svg');
  return (g?.textContent || '').trim() || 'more_horiz';
}

/** Short human label visible on a phone chip for icon-only desktop controls. */
function chipLabel(control) {
  if (control.tagName === 'INPUT' || control.tagName === 'SELECT') return '';
  if (control.querySelector('.rb-label, .fmt-big-label, .rb-combo-val, .sr-chip-label')) return '';
  if ([...control.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) return '';
  return (control.getAttribute('aria-label') || control.title || '')
    .replace(/\s*\(.*\)\s*$/, '').trim();
}

function fold(group) {
  if (done.has(group)) return;
  const label = (group.querySelector('.rgroup-label')?.textContent || group.getAttribute('data-group') || 'Tools').trim();
  const holder = group.querySelector('.rgroup-ctl') || group;
  const controls = [...holder.querySelectorAll('button, input, select')];
  if (!controls.length) return;

  const tile = document.createElement('button');
  tile.type = 'button';
  tile.className = 'rb-btn rb-l rb-folded sr-phone-fold';
  tile.setAttribute('aria-label', label);
  tile.setAttribute('aria-expanded', 'false');
  const ico = document.createElement('span');
  ico.className = 'ms';
  ico.textContent = iconText(group);
  const cap = document.createElement('span');
  cap.className = 'rb-label';
  cap.textContent = label;
  const caret = document.createElement('span');
  caret.className = 'ms';
  caret.textContent = 'expand_more';
  tile.append(ico, cap, caret);
  group.prepend(tile);

  tile.addEventListener('click', (e) => {
    e.stopPropagation();
    if (open && open.tile === tile) { closePop(); return; }
    closePop();
    const pop = document.createElement('div');
    pop.className = 'popmenu suite-ribbon-pop sr-phone-pop';
    pop.setAttribute('role', 'menu');
    const title = document.createElement('div');
    title.className = 'sr-pop-title';
    title.textContent = label;
    pop.appendChild(title);
    const rows = document.createElement('div');
    rows.className = 'rb-rows';
    const row = document.createElement('div');
    row.className = 'rb-row';
    for (const c of controls) {
      const text = chipLabel(c);
      if (text) {
        const s = document.createElement('span');
        s.className = 'sr-chip-label';
        s.textContent = text;
        c.appendChild(s);
      }
      row.appendChild(c);
    }
    rows.appendChild(row);
    pop.appendChild(rows);
    document.body.appendChild(pop);
    const r = tile.getBoundingClientRect();
    const w = pop.offsetWidth;
    const left = Math.max(8, Math.round((innerWidth - w) / 2));
    pop.style.left = `${left}px`;
    pop.style.top = `${Math.min(r.bottom + 2, innerHeight - pop.offsetHeight - 4)}px`;
    tile.setAttribute('aria-expanded', 'true');
    open = { pop, items: row, holder, tile };
    setTimeout(() => document.addEventListener('pointerdown', onOutside, true), 0);
  });

  done.set(group, { holder, tile });
  group.classList.add('sr-phone-folded');
}

function unfold(group) {
  const rec = done.get(group);
  if (!rec) return;
  if (open && open.tile === rec.tile) closePop();
  for (const chip of group.querySelectorAll('.sr-chip-label')) chip.remove();
  rec.tile.remove();
  group.classList.remove('sr-phone-folded');
  done.delete(group);
}

function sync() {
  if (!MQ.matches) {
    closePop();
    for (const g of [...done.keys()]) unfold(g);
    return;
  }
  for (const panel of document.querySelectorAll('.ribbon-panel')) {
    if (panel.id === 'panelFile' || panel.id === 'panelHome' || panel.classList.contains('file-page')) continue;
    for (const g of panel.querySelectorAll('.rgroup')) fold(g);
  }
}

window.__suitePhoneSyncFold = sync;
const obs = new MutationObserver(() => { if (MQ.matches) sync(); });
obs.observe(document.body, { attributes: true, attributeFilter: ['class'], subtree: true });
MQ.addEventListener('change', sync);
window.addEventListener('resize', () => { if (MQ.matches) sync(); });
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', sync);
else sync();
