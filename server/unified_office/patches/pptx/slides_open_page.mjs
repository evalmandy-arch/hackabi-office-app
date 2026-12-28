/** Host-owned open page parity with Sheets (?mode=wopi) and Writer. */
const params = new URLSearchParams(location.search);
if (params.get('mode') === 'wopi') {
  document.documentElement.classList.add('suite-host-owned');
}
// Slides' legacy link-room socket speaks the OpenCalc JSON protocol, which the
// /collab OpenDoc binary relay cannot serve. Strip ?room= before the engine's
// presence module boots so it never enters a "Reconnecting..." loop; the
// enterprise Share dialog owns sharing from here.
if (params.has('room') && !params.has('file')) {
  params.delete('room');
  const q = params.toString();
  history.replaceState(null, '', location.pathname + (q ? '?' + q : '') + location.hash);
}
if (document.documentElement.classList.contains('suite-host-owned')) {
  const style = document.createElement('style');
  style.textContent = `
    .suite-host-owned .rb-backstage .rb-rail-item[data-cmd="file.new"],
    .suite-host-owned .rb-backstage .rb-rail-item[data-cmd="file.open"],
    .suite-host-owned .rb-backstage .rb-rail-item[data-cmd="file.print"] { display: none !important; }
  `;
  document.head.appendChild(style);
}
