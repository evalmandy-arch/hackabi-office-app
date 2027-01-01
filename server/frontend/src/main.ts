import './index.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { spritePlugin } from 'frappe-ui/experimental'

import App from '@/App.vue'
import router from '@/router'
import { configureFrappeUI } from '@/boot/config'
import { loadTenantConfig } from '@/boot/tenantConfig'
import { refreshFlowAvailability } from '@/apps/flow/availability'
import { translationPlugin } from '@/boot/translation'
import { userResource, getSessionUser } from '@/boot/session'
import { initSentry } from '@/boot/sentry'
import { initNativeApp } from '@/utils/native'
import { startQueueFlush } from '@/utils/offline'
import { warmEngines } from '@/utils/engineWarmup'
import { ensureFlowEditorBridge } from '@/utils/flowEditorBridge'

// Tenant branding, enabled apps and app URLs before anything renders. A
// failure keeps the same-origin defaults, never a hardcoded host.
await loadTenantConfig()

// One frappe-ui resource/session configuration for the whole suite.
configureFrappeUI()
if (getSessionUser()) {
  userResource.fetch()
}

const app = createApp(App)

await initSentry(app, router)

app.use(createPinia())
app.use(router)
app.use(spritePlugin)
app.use(translationPlugin)

router.isReady().then(() => {
  app.mount('#app')
  // Hide the Assistant tile unless Flow is enabled for this user.
  refreshFlowAvailability()
  // Answer Flow's open-document read/edit tools in the editor tab.
  ensureFlowEditorBridge()
  // Anything queued while offline sends as soon as the app can reach the
  // server, whichever app the user opens first. The Forms runtime calls this
  // too; it only ever installs one listener per page.
  startQueueFlush()
  // Prime the engines in the background so the first editor opens in a snap.
  warmEngines()

  // Inside the installed app only: deep links, the back button, and files
  // opened via "Open with"/Share. A no-op in a browser.
  void initNativeApp(router)

  // Offline support for the whole suite: the service worker caches the app
  // shell, the JS/CSS bundles and opened files, so the app opens and files
  // open without a connection (document editing still needs the server).
  // SlidesShell registers the same worker; registering twice is a no-op.
  if (import.meta.env.PROD && 'serviceWorker' in navigator) {
    navigator.serviceWorker
      // ignore the HTTP cache for the worker itself: a stale worker keeps an
      // old shell and old engine assets alive after a release.
      .register('/service-worker.js', { updateViaCache: 'none' })
      .then((registration) => {
        void registration.update()
        // A backgrounded PWA is often reopened for hours; check on return too.
        window.addEventListener('focus', () => void registration.update())
      })
      .catch(() => {})
  }
})
