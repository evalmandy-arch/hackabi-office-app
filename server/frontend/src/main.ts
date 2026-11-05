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
  // server, whichever app the user opens first. The Rooms and Forms runtimes
  // call this too; it only ever installs one listener per page.
  startQueueFlush()
})
