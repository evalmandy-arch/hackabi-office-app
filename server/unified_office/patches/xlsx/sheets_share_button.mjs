/**
 * Sheets (`suite.html`) mounts only the grid; its chrome is composed by the
 * parent Suite page. Add the same neutral Slides-style Share control and
 * effective-mode indicator that Writer and Slides carry, wired to the shared
 * enterprise Share dialog (`enterprise_share.mjs`).
 */
function install() {
  if (document.querySelector('.suite-sheets-share-bar')) return;
  const bar = document.createElement('div');
  bar.className = 'suite-sheets-share-bar';
  const mode = document.createElement('span');
  mode.className = 'suite-share-mode';
  mode.textContent = 'Editing';
  const share = document.createElement('button');
  share.type = 'button';
  share.className = 'rb-end-btn suite-share-btn rb-share';
  share.textContent = 'Share';
  share.setAttribute('aria-label', 'Share');
  bar.append(mode, share);
  document.body.appendChild(bar);
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install);
else install();
setTimeout(install, 400);
