<template>
  <div class="flex h-full min-h-0 flex-col items-center justify-center bg-surface-base px-6 py-10 text-center">
    <SuiteLogo :height="28" />
    <div
      class="mt-6 flex size-12 items-center justify-center rounded-8 border border-outline-gray-1 bg-surface-white"
    >
      <img :src="app.logo" class="size-8" alt="" />
    </div>
    <h1 class="mt-4 text-xl-semibold text-ink-gray-9">{{ app.name }}</h1>
    <p class="mt-2 max-w-md text-p-base text-ink-gray-6">
      {{ __('{0} is part of Home Office, but its service is not running on this site yet.', [app.name]) }}
    </p>
    <p class="mt-1 max-w-md text-p-sm text-ink-gray-5">
      {{ __('Ask an administrator to start it from Admin → App services and add the site keys. Once it is running, this address opens the app directly.') }}
    </p>
    <div class="mt-6 flex flex-wrap items-center justify-center gap-2">
      <Button variant="solid" :label="__('Back to apps')" @click="router.push('/suite')" />
      <Button
        v-if="isDeskAdmin"
        variant="outline"
        :label="__('Admin → App services')"
        @click="router.push('/admin')"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, usePageMeta } from 'frappe-ui'
import { useRoute, useRouter } from 'vue-router'

import { isDeskAdmin } from '@/apps/admin/access'
import { SUITE_EXTERNAL_APPS } from '@/apps/registry'
import SuiteLogo from '@/components/SuiteLogo.vue'
import { appPageMeta } from '@/utils/documentTitle'

const route = useRoute()
const router = useRouter()
const app = SUITE_EXTERNAL_APPS.find((item) => item.id === route.meta.appId) || SUITE_EXTERNAL_APPS[0]

usePageMeta(() => appPageMeta(app.name, app.name))
</script>
