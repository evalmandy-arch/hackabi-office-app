/**
 * Single AI architecture: Flow is the only AI surface in Suite.
 *
 * The embedded editor engines still ship their own standalone AI provider
 * settings (OpenDoc `Settings -> AI and add-ins`, OpenCalc/OpenPresent provider
 * form). Suite hides the engine docks in CSS already; this also removes the
 * remaining settings entry points from the framed engine so a person cannot
 * configure a provider, key or model inside an individual editor.
 *
 * The frames are same-origin, so the host page can inject one stylesheet into
 * the engine document. No engine code or state is touched.
 */
const STYLE_ID = 'suite-flow-only-ai'

const HIDE_AI_SETTINGS = `
  #settingsTabAi,
  #settingsAiSection,
  [data-settings-tab="ai"],
  [data-settings-page="ai"],
  #aiProviderSection,
  .casual-ai-rail,
  .casual-ai-dock {
    display: none !important;
  }
`

export function hideEngineAiSettings(frame: HTMLIFrameElement | null | undefined): void {
  const doc = frame?.contentDocument
  if (!doc?.head) return
  if (!doc.getElementById(STYLE_ID)) {
    const style = doc.createElement('style')
    style.id = STYLE_ID
    style.textContent = HIDE_AI_SETTINGS
    doc.head.appendChild(style)
  }
  // If the engine opens on its AI tab, move it to General so the dialog is
  // never blank once the tab is hidden.
  const aiTab = doc.querySelector<HTMLElement>(
    '#settingsTabAi[aria-selected="true"], #settingsTabAi.active, [data-settings-tab="ai"][aria-selected="true"]',
  )
  if (aiTab) {
    doc.getElementById('settingsTabGeneral')?.click()
  }
}
