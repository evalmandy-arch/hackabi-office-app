/**
 * Enterprise sharing for Writer, backed by the deployed Suite Drive permission
 * API (Frappe `Drive Permission` rows: read / comment / write / share / upload,
 * owner, site users, groups, and anyone-with-link grants).
 *
 * No relay or new backend module is needed: `suite.drive.api.files.update_access`,
 * `suite.drive.api.permissions.get_shared_with_list`, `get_general_access`,
 * `get_user_access` and `suite.drive.api.product.get_users` are already live.
 *
 * The dialog mirrors Google Workspace's Share surface: add people as Viewer /
 * Commenter / Editor, change or revoke roles, set general link access with its
 * own edit limitation, copy the document link, and reflect the effective access
 * in the editing mode of the open editor.
 */
const GENERAL_USER = '$GENERAL';
const GROUP_PREFIX = '$GROUP:';

const ROLES = {
  viewer: { label: 'Viewer', read: 1, comment: 0, write: 0, share: 0, upload: 0 },
  commenter: { label: 'Commenter', read: 1, comment: 1, write: 0, share: 0, upload: 0 },
  editor: { label: 'Editor', read: 1, comment: 1, write: 1, share: 1, upload: 1 },
};

let modal = null;
let state = { file: '', access: {}, general: {}, shared: [], users: [], groups: [] };

function csrfToken() {
  let token = '';
  try { token = window.parent?.csrf_token || window.csrf_token || ''; } catch { token = window.csrf_token || ''; }
  if (token) return token;
  const m = /(?:^|;\s*)csrf_token=([^;]+)/.exec(document.cookie);
  return m ? decodeURIComponent(m[1]) : '';
}

function driveFileId() {
  const q = new URLSearchParams(location.search).get('file') || new URLSearchParams(location.search).get('entity');
  if (q) return q;
  try {
    const p = window.parent?.location;
    if (p && p.origin === location.origin) {
      const m = /(?:^|\/)(?:docx|pptx|xlsx)\/([A-Za-z0-9_-]{6,})/i.exec(p.pathname)
        || /(?:^|\/)sheets\/([A-Za-z0-9_-]{10,})(?:\/|$)/i.exec(p.pathname)
        || /(?:^|\/)slides\/([A-Za-z0-9_-]{10,})(?:\/|$)/i.exec(p.pathname);
      if (m) return m[1];
      const pq = new URLSearchParams(p.search).get('file');
      if (pq) return pq;
    }
  } catch { /* cross-origin: no file id */ }
  return '';
}

async function api(method, args = {}) {
  const response = await fetch(`/api/method/${method}`, {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      'X-Frappe-CSRF-Token': csrfToken(),
    },
    body: JSON.stringify(args),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || payload.exc_type || payload._server_messages) {
    let message = payload.message || payload.exception || `Request failed (${response.status})`;
    if (typeof message === 'string' && message.trim().startsWith('[')) {
      try { message = JSON.parse(JSON.parse(message)[0]).message || message; } catch { /* */ }
    }
    throw new Error(String(message).replace(/<[^>]+>/g, ''));
  }
  return payload.message;
}

function roleBits(role) { return ROLES[role] || ROLES.viewer; }

function roleFromBits(p) {
  if (p?.write) return 'editor';
  if (p?.comment) return 'commenter';
  return 'viewer';
}

function generalMode() {
  const g = state.general || {};
  if (!g.read) return 'restricted';
  return g.type === 'public' ? 'anyone' : 'site';
}

function shareUrl() {
  try {
    if (window.parent?.location?.origin === location.origin) return window.parent.location.href;
  } catch { /* */ }
  return location.href;
}

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

function toast(message) {
  let el = document.querySelector('.suite-share-toast');
  if (!el) {
    el = h('div', 'suite-share-toast');
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.classList.add('is-on');
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.remove('is-on'), 3200);
}

/** Reflect effective file permission in the editor's editing mode. */
function reflectAccess() {
  const a = state.access || {};
  const body = document.body;
  body.classList.toggle('suite-view-only', !a.write);
  body.classList.toggle('suite-comment-only', !!a.comment && !a.write);
  const text = document.getElementById('headerModeText');
  const icon = document.getElementById('headerModeIcon');
  const btn = document.getElementById('headerModeBtn');
  if (text && a.write === 0) {
    text.textContent = a.comment ? 'Commenting' : 'Viewing';
    if (icon) icon.textContent = a.comment ? 'comment' : 'visibility';
    if (btn) btn.setAttribute('data-mode', a.comment ? 'suggesting' : 'viewing');
  } else if (text && a.write) {
    text.textContent = 'Editing';
    if (icon) icon.textContent = 'edit';
  }
  // Slides' Editing mode button and Sheets' injected mode indicator.
  const label = a.write === 0 ? (a.comment ? 'Commenting' : 'Viewing') : 'Editing';
  for (const el of document.querySelectorAll('.rb-mode .rb-end-label, .suite-share-mode')) {
    el.textContent = label;
  }
}

async function refresh() {
  if (!state.file) return;
  const entity = state.file;
  const [access, general, shared, users, groups] = await Promise.all([
    api('suite.drive.api.permissions.get_user_access', { entity }),
    api('suite.drive.api.permissions.get_general_access', { entity }).catch(() => ({ type: 'restricted' })),
    api('suite.drive.api.permissions.get_shared_with_list', { entity }).catch(() => []),
    api('suite.drive.api.product.get_users').catch(() => []),
    api('suite.drive.api.product.get_user_groups').catch(() => []),
  ]);
  state = { file: entity, access: access || {}, general: general || {}, shared: shared || [], users: users || [], groups: groups || [] };
  reflectAccess();
  if (modal) render();
}

async function setShare(user, role) {
  const bits = roleBits(role);
  await api('suite.drive.api.files.update_access', {
    entity_name: state.file,
    method: 'share',
    user,
    read: bits.read,
    comment: bits.comment,
    write: bits.write,
    share: bits.share,
    upload: bits.upload,
    deny: 0,
  });
  await refresh();
}

async function removeShare(user) {
  await api('suite.drive.api.files.update_access', {
    entity_name: state.file,
    method: 'unshare',
    user,
  });
  await refresh();
}

function roleSelect(current, onPick, disabled) {
  const sel = h('select', 'suite-share-role');
  sel.setAttribute('aria-label', 'Access level');
  for (const [key, info] of Object.entries(ROLES)) {
    const opt = h('option', '', info.label);
    opt.value = key;
    if (key === current) opt.selected = true;
    sel.appendChild(opt);
  }
  sel.disabled = !!disabled;
  sel.addEventListener('change', () => onPick(sel.value).catch((e) => toast(e.message)));
  return sel;
}

function render() {
  const canShare = !!state.access?.share;
  const card = modal.querySelector('.suite-share-card');
  card.replaceChildren();

  const head = h('header', 'suite-share-head');
  head.appendChild(h('h2', '', 'Share'));
  const close = h('button', 'suite-share-close');
  close.type = 'button';
  close.setAttribute('aria-label', 'Close');
  close.innerHTML = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><use href="#fi-dismiss"></use></svg>';
  close.addEventListener('click', closeModal);
  head.appendChild(close);
  card.appendChild(head);

  // Add people
  const add = h('div', 'suite-share-add');
  const input = h('input', 'suite-share-input');
  input.type = 'text';
  input.placeholder = 'Add people by name or email';
  input.setAttribute('aria-label', 'Add people by name or email');
  const list = h('datalist', 'suite-share-people-list');
  list.id = 'suiteSharePeopleList';
  for (const u of state.users) {
    const opt = h('option', '', `${u.full_name || u.name} (${u.name})`);
    opt.value = u.name;
    list.appendChild(opt);
  }
  for (const g of state.groups) {
    const label = g.name || g.full_name;
    if (!label) continue;
    const opt = h('option', '', `Group: ${label}`);
    opt.value = `${GROUP_PREFIX}${label}`;
    list.appendChild(opt);
  }
  input.setAttribute('list', list.id);
  const newRole = roleSelect('viewer', () => {}, false);
  const invite = h('button', 'suite-share-primary', 'Share');
  invite.type = 'button';
  invite.disabled = !canShare;
  invite.addEventListener('click', async () => {
    const raw = input.value.trim();
    if (!raw) return;
    let user = raw;
    const match = state.users.find((u) =>
      u.name?.toLowerCase() === raw.toLowerCase() ||
      u.email?.toLowerCase() === raw.toLowerCase() ||
      (u.full_name || '').toLowerCase() === raw.toLowerCase());
    if (match) user = match.name;
    try {
      await setShare(user, newRole.value);
      input.value = '';
      toast(`Shared with ${match?.full_name || raw} as ${ROLES[newRole.value].label}`);
    } catch (e) { toast(e.message); }
  });
  add.append(input, list, newRole, invite);
  card.appendChild(add);

  // General access
  const general = h('section', 'suite-share-section');
  general.appendChild(h('h3', '', 'General access'));
  const grow = h('div', 'suite-share-row');
  const mode = h('select', 'suite-share-select');
  mode.setAttribute('aria-label', 'General access');
  for (const [value, label] of [
    ['restricted', 'Restricted'],
    ['site', 'Anyone at Hackabi with the link'],
    ['anyone', 'Anyone with the link'],
  ]) {
    const opt = h('option', '', label);
    opt.value = value;
    if (value === generalMode()) opt.selected = true;
    mode.appendChild(opt);
  }
  mode.disabled = !canShare;
  const gRole = roleSelect(roleFromBits(state.general), () => {}, !canShare || generalMode() === 'restricted');
  const onGeneral = async () => {
    try {
      if (mode.value === 'restricted') {
        await removeShare('');
        await removeShare(GENERAL_USER);
      } else {
        const target = mode.value === 'site' ? GENERAL_USER : '';
        await setShare(target, gRole.value);
      }
      toast('General access updated');
    } catch (e) { toast(e.message); }
  };
  mode.addEventListener('change', async () => {
    gRole.disabled = !canShare || mode.value === 'restricted';
    await onGeneral();
  });
  grow.append(mode, gRole);
  general.appendChild(grow);
  general.appendChild(h('p', 'suite-share-hint',
    generalMode() === 'restricted'
      ? 'Only people with access can open with the link.'
      : `People with the link can ${ROLES[roleFromBits(state.general)].label.toLowerCase()} this file.`));
  card.appendChild(general);

  // People with access
  const people = h('section', 'suite-share-section');
  people.appendChild(h('h3', '', 'People with access'));
  for (const p of state.shared) {
    const row = h('div', 'suite-share-row');
    const who = h('div', 'suite-share-person');
    const avatar = h('span', 'suite-share-avatar', (p.full_name || p.email || p.user || '?').slice(0, 1).toUpperCase());
    const meta = h('div', 'suite-share-meta');
    meta.appendChild(h('strong', '', p.full_name || p.user || p.email || ''));
    meta.appendChild(h('span', 'suite-share-email', p.email || p.user || ''));
    who.append(avatar, meta);
    row.appendChild(who);
    if (p.is_owner || p.owner_only || (!('read' in p) && !('write' in p))) {
      row.appendChild(h('span', 'suite-share-owner', 'Owner'));
    } else {
      row.appendChild(roleSelect(roleFromBits(p), (role) => setShare(p.user, role), !canShare));
      const remove = h('button', 'suite-share-remove', 'Remove');
      remove.type = 'button';
      remove.disabled = !canShare;
      remove.addEventListener('click', () => removeShare(p.user).then(() => toast('Access removed')).catch((e) => toast(e.message)));
      row.appendChild(remove);
    }
    people.appendChild(row);
  }
  card.appendChild(people);

  // Link + footer
  const foot = h('footer', 'suite-share-foot');
  const copy = h('button', 'suite-share-copy', 'Copy link');
  copy.type = 'button';
  copy.addEventListener('click', async () => {
    const url = shareUrl();
    try { await navigator.clipboard.writeText(url); toast('Link copied to clipboard'); }
    catch { toast(url); }
  });
  const done = h('button', 'suite-share-done', 'Done');
  done.type = 'button';
  done.addEventListener('click', closeModal);
  foot.append(copy, done);
  card.appendChild(foot);
}

function closeModal() {
  modal?.remove();
  modal = null;
}

async function open() {
  state.file = driveFileId();
  if (!modal) {
    modal = h('div', 'suite-share-modal');
    modal.innerHTML = '<div class="suite-share-backdrop"></div><section class="suite-share-card" role="dialog" aria-modal="true" aria-label="Share"></section>';
    document.body.appendChild(modal);
    modal.querySelector('.suite-share-backdrop').addEventListener('click', closeModal);
  }
  render();
  try {
    await refresh();
  } catch (e) {
    toast(e.message || 'Could not load sharing settings');
  }
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && modal) closeModal();
}, true);

// Intercept Share in Writer, Slides and Sheets so all three open the same
// enterprise dialog whenever a Drive file is attached.
document.addEventListener('click', (e) => {
  const t = e.target.closest?.('#shareBtn, #suiteShareBtn, .rb-share, [data-op-proxy="file.share"], [data-cmd="file.share"]');
  if (!t || !driveFileId()) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  open();
}, true);

// When opened from Drive, Share is available through the Frappe permission API
// even if a WebSocket collaboration relay is not configured.
function revealShare() {
  if (!driveFileId()) return;
  const btn = document.getElementById('shareBtn');
  if (btn) { btn.hidden = false; btn.disabled = false; }
  for (const el of document.querySelectorAll('.rb-share, .suite-share-btn')) {
    el.disabled = false;
    el.hidden = false;
  }
}

// Reflect effective permission on load when opened from Drive.
revealShare();
setTimeout(() => { revealShare(); if (driveFileId()) refresh().catch(() => {}); }, 1200);
setTimeout(() => { revealShare(); if (driveFileId()) refresh().catch(() => {}); }, 3500);

window.__suiteOpenShare = open;
export { open, refresh, driveFileId, ROLES };
