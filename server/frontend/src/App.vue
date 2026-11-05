<template>
  <router-view v-if="isStandalone" />
  <SuiteLayout v-else>
    <router-view />
  </SuiteLayout>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import SuiteLayout from '@/shell/SuiteLayout.vue'

// A public form owns the whole page: it is drawn for someone with no account,
// so the suite's chrome (tray, sidebar, avatar) must not wrap it.
const route = useRoute()
const isStandalone = computed(() => !!route.meta.standalone)
</script>
