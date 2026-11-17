import './index.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { spritePlugin } from 'frappe-ui/experimental'

import App from '@/App.vue'
import router from '@/router'
import { configureFrappeUI } from '@/boot/config'
import { translationPlugin } from '@/boot/translation'
import { userResource, getSessionUser } from '@/boot/session'
import { initSentry } from '@/boot/sentry'
import { initNativeApp } from '@/utils/native'
import { startQueueFlush } from '@/utils/offline'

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
  // Anything queued while offline sends as soon as the app can reach the
  // server, whichever app the user opens first. The Forms runtime calls this
  // too; it only ever installs one listener per page.
  startQueueFlush()

  // Inside the installed app only: deep links, the back button, and files
  // opened via "Open with"/Share. A no-op in a browser.
  void initNativeApp(router)

  // Offline support for the whole suite: the service worker caches the app
  // shell, the JS/CSS bundles and opened files, so the app opens and files
  // open without a connection (document editing still needs the server).
  // SlidesShell registers the same worker; registering twice is a no-op.
  if (import.meta.env.PROD && 'serviceWorker' in navigator) {
    navigator.serviceWorker.register('/service-worker.js').catch(() => {})
  }
})
