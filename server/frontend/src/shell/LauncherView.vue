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
            :to="app.href ? undefined : app.prefix"
            :href="app.href"
            :logo="app.logo"
            :label="app.name"
          />

          <LauncherTile :logo="settingsLogo" :label="__('Settings')" @click="openSettings()" />
        </div>
      </div>
    </div>

    <SuiteSettingsDialog v-model:open="showSettings" v-model:tab="settingsTab" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { toast } from 'frappe-ui'
import { useRouter } from 'vue-router'

import { getLauncherApps } from '@/apps/registry'
import { appEnabled, ensureAccess } from '@/apps/admin/access'
import { useStartMeeting } from '@/apps/meet/composables/useStartMeeting'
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
const { startMeeting } = useStartMeeting()

const composeMail = () => router.push({ path: '/mail', query: { compose: '1' } })

const startInstantMeeting = () => startMeeting('open')

const createCalendarEvent = async () => {
  const { userStore } = await import('@/apps/calendar/stores/user')
  const calendarStore = userStore()
  try {
    if (!calendarStore.userResource.data) await calendarStore.userResource.fetch()
    if (!calendarStore.accountId) {
      toast.error('Set up Calendar before creating an event.')
      return
    }
    await router.push({ path: '/calendar', query: { new: '1' } })
  } catch {
    toast.error('Could not load Calendar account.')
  }
}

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
        run: () => router.push('/sheets/new'),
      },
      {
        id: 'suite-new-presentation',
        label: 'New presentation',
        enterHint: 'create presentation',
        icon: 'lucide-presentation',
        keywords: ['create', 'slides'],
        run: () => router.push('/slides/presentation/new'),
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
      return !appId || appEnabled(appId)
    }),
  },
])

onMounted(() => {
  setupTheme()
  document.documentElement.style.overscrollBehavior = 'none'
  // Refresh app access so an admin's change lands without a reload.
  ensureAccess()
})

onUnmounted(() => {
  document.documentElement.style.overscrollBehavior = ''
  unregisterPaletteGroups()
})
</script>
