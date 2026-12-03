<template>
  <EditorLanding
    editor="writer"
    name="Writer"
    :engine-root="'/assets/suite/unified/opendoc'"
    :frame-query="frameQuery"
    document-route="writer-docx"
    create-kind="docx"
    noun="document"
    file-hint="Open a Word document (.docx) from Drive. It stays in this browser."
    file-icon="document"
    :sandbox="sandbox"
  />
</template>

<script setup lang="ts">
import EditorLanding from '@/components/office/EditorLanding.vue'

// hostIo grants the engine's host-only file commands; the landing starts on
// File, skips the missing demo document, and hides the upstream brand.
const frameQuery = `?mode=owner&chrome=-brand&hostIo=1&hostOrigin=${encodeURIComponent(window.location.origin)}&start=file&suiteLanding=1&blank=1`
const sandbox = 'allow-scripts allow-same-origin allow-modals'
</script>
