<template>
  <EditorLanding
    editor="sheets"
    name="Sheets"
    :engine-root="'/assets/suite/unified/xlsx'"
    frame-query="?landing=1"
    document-route="sheets-open-calc"
    create-kind="xlsx"
    noun="spreadsheet"
    file-hint="Open a spreadsheet (.xlsx) from Drive. It stays in this browser."
    file-icon="grid"
    :sandbox="sandbox"
  />
</template>

<script setup lang="ts">
import EditorLanding from '@/components/office/EditorLanding.vue'

const sandbox = 'allow-scripts allow-same-origin'
</script>
