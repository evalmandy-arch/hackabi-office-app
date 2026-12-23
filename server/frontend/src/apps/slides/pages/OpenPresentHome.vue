<template>
  <EditorLanding
    editor="present"
    name="Present"
    :engine-root="'/assets/suite/unified/pptx'"
    frame-query="?landing=1"
    document-route="slides-open-present"
    create-kind="pptx"
    noun="presentation"
    file-hint="Open a PowerPoint presentation (.pptx) from Drive. It stays in this browser."
    file-icon="slide_multiple"
    :sandbox="sandbox"
  />
</template>

<script setup lang="ts">
import EditorLanding from '@/components/office/EditorLanding.vue'

// Save As, downloads and the fullscreen button need these frame capabilities.
const sandbox = 'allow-scripts allow-same-origin allow-modals allow-downloads'
</script>
