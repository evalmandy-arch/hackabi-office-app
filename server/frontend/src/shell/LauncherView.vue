<template>
  <!-- '/suite' launcher: the Home Office app switcher. -->
  <div class="flex h-full flex-col">
    <div class="flex-1 overflow-auto">
      <div class="mx-auto flex min-h-full max-w-5xl flex-col px-6 pt-[8%] pb-16">
        <div class="mb-12 flex justify-center">
          <img
            :src="brandLockupLight"
            alt="Home Office"
            class="h-24 w-auto dark:hidden sm:h-28"
            draggable="false"
          />
          <img
            :src="brandLockupDark"
            alt="Home Office"
            class="hidden h-24 w-auto dark:block sm:h-28"
            draggable="false"
          />
        </div>

        <div class="mx-auto grid grid-cols-3 gap-x-10 gap-y-10 min-[480px]:grid-cols-4 min-[480px]:gap-x-20">
          <LauncherTile
            v-for="app in apps"
            :key="app.id"
            :logo="app.logo"
            :label="app.name"
            @click="openLauncherApp(app)"
            @mouseenter="prefetchApp(app)"
            @focusin="prefetchApp(app)"
          />

          <LauncherTile :logo="settingsLogo" :label="__('Settings')" @click="openSettings()" />
        </div>

        <!-- Inside the installed shell only: what build this is. When a fix
             lands it has to be visible here before you can tell whether the
             phone is running it. Ink on the ink-gray palette, not a badge. -->
        <div v-if="shellVersion" class="mt-10 text-center text-xs text-ink-gray-5 select-none">
          Home Office {{ shellVersion }}
        </div>
      </div>
    </div>

    <SuiteSettingsDialog v-model:open="showSettings" v-model:tab="settingsTab" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getLauncherApps, appAvailable } from '@/apps/registry'
import { appEnabled, ensureAccess } from '@/apps/admin/access'
import { openApp } from '@/composables/useAppSwitcher'
import { getShellVersion } from '@/utils/native'
import settingsLogo from '@/assets/app-logos/settings.svg'
import brandLockupDark from '@/assets/brand/logo-lockup-dark.png'
import brandLockupLight from '@/assets/brand/logo-lockup-light.png'
import LauncherTile from '@/shell/LauncherTile.vue'
import SuiteSettingsDialog from '@/shell/settings/SuiteSettingsDialog.vue'
import { openSettings, settingsTab, showSettings } from '@/shell/settings/useSettingsDialog'
import { useRootStore } from '@/stores/root'
import { setupTheme } from '@/utils/setupTheme'

const apps = computed(() => getLauncherApps())
const router = useRouter()
const root = useRootStore()
// Non-null only inside the installed Android shell; renders the footer line.
const shellVersion = ref<string | null>(null)

// Every launch is its own destination — a new tab on the web, a separate
// task inside the installed Android shell — so an app you start never
// replaces the launcher or an app you already have open.
// Warm a route's lazy chunk before the click. The router keeps the import
// function on the matched record, so calling it is exactly the work a
// navigation would do — without changing the current route.
const prefetched = new Set<string>()
const prefetchApp = (app: (typeof apps.value)[number]) => {
  const path = app.href ?? app.prefix
  if (prefetched.has(path)) return
  prefetched.add(path)
  try {
    for (const record of router.resolve(path).matched) {
      const load = record.components?.default as unknown as (() => Promise<unknown>) | undefined
      if (typeof load === 'function') void load().catch(() => {})
    }
  } catch {
    // A route that cannot be resolved simply has nothing to warm.
  }
}

onMounted(() => {
  // After first paint, warm the most common apps a few at a time. This keeps
  // the launcher fast to show and the next app fast to open.
  const warm = () => apps.value.slice(0, 6).forEach((app, index) => setTimeout(() => prefetchApp(app), index * 150))
  const idle = (window as Window & { requestIdleCallback?: (fn: () => void) => void }).requestIdleCallback
  if (idle) idle(warm)
  else setTimeout(warm, 600)
})

const openLauncherApp = (app: (typeof apps.value)[number]) => {
  openApp(router, {
    name: app.id,
    title: app.name,
    route: app.href ?? app.prefix,
    logo: app.logo,
    spa: !app.href,
  })
}
const openAt = (route: string) => () =>
  openApp(router, { name: route, title: route, route, spa: true, logo: '' })

const composeMail = openAt('/mail?compose=1')
const startInstantMeeting = openAt('/meet')
const createCalendarEvent = openAt('/calendar?new=1')
const createSheet = openAt('/sheets')
const createPresentation = openAt('/slides')

// Which app each launcher shortcut opens. A shortcut for an app this account
// cannot use is not offered in the palette either, so it never advertises an
// app the launcher has hidden.
const paletteCommandApps: Record<string, string> = {
  'suite-compose-mail': 'mail',
  'suite-start-instant-meet': 'meet',
  'suite-new-event': 'calendar',
  'suite-new-sheet': 'sheets',
  'suite-new-presentation': 'slides',
}

const unregisterPaletteGroups = root.registerPaletteGroups('suite-launcher', () => [
  {
    commands: [
      {
        id: 'suite-compose-mail',
        label: 'Compose mail',
        enterHint: 'compose mail',
        icon: 'lucide-pencil',
        keywords: ['new', 'email', 'message'],
        run: composeMail,
      },
      {
        id: 'suite-start-instant-meet',
        label: 'Start instant meet',
        enterHint: 'start instant meet',
        icon: 'lucide-zap',
        keywords: ['new', 'open', 'meeting'],
        run: startInstantMeeting,
      },
      {
        id: 'suite-new-event',
        label: 'New event',
        enterHint: 'create event',
        icon: 'lucide-calendar-plus',
        keywords: ['create', 'calendar'],
        run: createCalendarEvent,
      },
      {
        id: 'suite-new-sheet',
        label: 'New sheet',
        enterHint: 'create sheet',
        icon: 'lucide-table-2',
        keywords: ['create', 'spreadsheet', 'sheets'],
        run: createSheet,
      },
      {
        id: 'suite-new-presentation',
        label: 'New presentation',
        enterHint: 'create presentation',
        icon: 'lucide-presentation',
        keywords: ['create', 'slides'],
        run: createPresentation,
      },
      {
        id: 'suite-settings',
        label: 'Settings',
        shortcut: 'Mod+Shift+Comma',
        enterHint: 'open settings',
        icon: 'lucide-settings',
        keywords: ['account', 'personal', 'preferences', 'workspace'],
        run: () => openSettings(),
      },
    ].filter((command) => {
      const appId = paletteCommandApps[command.id]
      return !appId || (appEnabled(appId) && appAvailable(appId))
    }),
  },
])

onMounted(() => {
  setupTheme()
  document.documentElement.style.overscrollBehavior = 'none'
  getShellVersion().then((v) => {
    shellVersion.value = v
  })
  // Refresh app access so an admin's change lands without a reload.
  ensureAccess()
})

onUnmounted(() => {
  document.documentElement.style.overscrollBehavior = ''
  unregisterPaletteGroups()
})
</script>
