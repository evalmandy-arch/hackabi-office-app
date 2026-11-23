<template>
  <div class="flex h-full w-full flex-col overflow-hidden bg-surface-white">
    <div class="relative flex-1 overflow-hidden">
      <iframe
        v-if="frameSrc"
        ref="frameEl"
        class="h-full w-full border-0"
        title="OpenPresent"
        :sandbox="sandbox"
        :src="frameSrc"
        allow="fullscreen"
        @load="onFrameLoad"
      />
      <div
        v-if="loading"
        class="absolute inset-0 grid place-items-center bg-surface-white/80 text-sm text-ink-gray-6"
      >
        {{ loadingLabel }}
      </div>
      <div
        v-if="error"
        class="absolute inset-0 grid place-items-center bg-surface-white p-6 text-center"
      >
        <div class="max-w-md space-y-2">
          <div class="text-base font-medium text-ink-gray-9">Slides could not be started</div>
          <div class="text-sm text-ink-gray-6">{{ error }}</div>
          <Button variant="outline" @click="reload">Try again</Button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Button, call, toast } from 'frappe-ui'
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const frameEl = ref<HTMLIFrameElement | null>(null)
const frameSrc = ref('')
const loading = ref(true)
const error = ref('')
const loadingLabel = ref('Starting Slides...')
const files = ref<any[]>([])

const sandbox = 'allow-scripts allow-same-origin allow-modals'
const ENGINE_ROOT = '/assets/suite/unified/pptx'
let observer: MutationObserver | null = null
let injectTimer: number | null = null

function slugFor(name: string) {
  return String(name || '')
    .replace(/\.[^.]+$/, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60)
}

async function resolveFrameSrc() {
  try {
    const response = await fetch(`${ENGINE_ROOT}/current.json`, { cache: 'no-store' })
    if (response.ok) {
      const manifest = await response.json() as { build?: string }
      const build = typeof manifest.build === 'string' ? manifest.build : ''
      if (/^[0-9a-z]{6,64}$/i.test(build)) return `${ENGINE_ROOT}/${build}/editor.html?landing=1`
    }
  } catch {}
  return `${ENGINE_ROOT}/editor.html?landing=1`
}

async function loadFiles() {
  try {
    const result = await call('suite.drive.api.office.list_files', { kind: 'slide', limit: 200 })
    files.value = Array.isArray(result) ? result : []
  } catch {
    files.value = []
  }
}

function openFile(file: any) {
  if (!file?.name) return
  router.push({ name: 'slides-open-present', params: { id: file.name, slug: slugFor(file.file_name) } })
}

async function createNew() {
  try {
    const result = await call('suite.drive.api.office.create', { kind: 'pptx' }) as any
    if (result?.name) {
      router.push({ name: 'slides-open-present', params: { id: result.name, slug: slugFor(result.file_name || '') } })
    } else if (result?.url) {
      window.location.assign(result.url)
    }
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : 'Could not create the presentation.')
  }
}

function showBackstage(doc: Document) {
  try {
    const fileBtn = [...doc.querySelectorAll('button')].find(b => (b.textContent || '').trim() === 'File') as HTMLButtonElement | undefined
    fileBtn?.click()
    // A landing has no document behind the page: going back would reveal an
    // empty deck that Drive never stored. Writer and Sheets hide the same
    // control on their landings.
    const back = doc.querySelector('.rb-back') as HTMLElement | null
    if (back) back.style.display = 'none'
    const openItem = [...doc.querySelectorAll('.rb-rail-item')].find(b => (b.textContent || '').trim() === 'Open') as HTMLButtonElement | undefined
    openItem?.click()
  } catch {}
}

function injectDriveIntoOpenPane() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  try {
    const pane = doc.querySelector('.rb-pane') as HTMLElement | null
    if (!pane) return
    // If Open pane isn't active, try to activate it.
    const openActive = !![...doc.querySelectorAll('.rb-rail-item')].find(b => (b.textContent || '').trim() === 'Open' && b.classList.contains('is-on'))
    if (!openActive) return

    let host = doc.getElementById('suite-drive-open') as HTMLElement | null
    if (!host) {
      // Replace local browse UI with Drive-backed list inside the Open page only.
      let page = pane.querySelector('section[data-page="open"], .rb-page-open') as HTMLElement | null
      if (!page) {
        // Fallback: find page section that looks like Open, or create one.
        page = [...pane.querySelectorAll('section.rb-page')].find(s => (s.querySelector('.rb-page-title')?.textContent || '').trim() === 'Open') as HTMLElement | null
      }
      if (!page) {
        page = doc.createElement('section')
        page.className = 'rb-page'
        page.setAttribute('data-page', 'open')
        const title = doc.createElement('h1')
        title.className = 'rb-page-title'
        title.textContent = 'Open'
        page.appendChild(title)
        pane.appendChild(page)
      }
      page.innerHTML = ''
      const title = doc.createElement('h1')
      title.className = 'rb-page-title'
      title.textContent = 'Open'
      const section = doc.createElement('div')
      section.className = 'rb-section'
      const head = doc.createElement('div')
      head.style.display = 'flex'
      head.style.alignItems = 'center'
      head.style.justifyContent = 'space-between'
      head.style.gap = '12px'
      head.style.marginBottom = '12px'
      const desc = doc.createElement('div')
      desc.textContent = 'Open a presentation from Drive.'
      desc.style.color = 'var(--ink-gray-6, #666)'
      const newBtn = doc.createElement('button')
      newBtn.type = 'button'
      newBtn.className = 'op-btn primary'
      newBtn.textContent = 'New presentation'
      newBtn.addEventListener('click', () => { void createNew() })
      head.append(desc, newBtn)
      host = doc.createElement('div')
      host.id = 'suite-drive-open'
      host.style.display = 'grid'
      host.style.gap = '8px'
      section.append(head, host)
      page.append(title, section)
      page.removeAttribute('hidden')
    }

    host.replaceChildren()
    if (!files.value.length) {
      const empty = doc.createElement('div')
      empty.textContent = 'No presentations in Drive yet.'
      empty.style.padding = '12px 0'
      host.appendChild(empty)
      return
    }
    for (const file of files.value) {
      const btn = doc.createElement('button')
      btn.type = 'button'
      btn.textContent = file.file_name || file.name || 'Untitled'
      btn.style.textAlign = 'left'
      btn.style.padding = '12px 14px'
      btn.style.border = '1px solid rgba(0,0,0,0.12)'
      btn.style.borderRadius = '8px'
      btn.style.background = 'white'
      btn.style.cursor = 'pointer'
      btn.addEventListener('click', () => openFile(file))
      host.appendChild(btn)
    }
  } catch {}
}

function injectDrive() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  showBackstage(doc)
  injectDriveIntoOpenPane()
}

function onFrameLoad() {
  const doc = frameEl.value?.contentDocument
  if (!doc) return
  // Try a few times as engine UI initializes.
  injectDrive()
  if (injectTimer) window.clearInterval(injectTimer)
  let tries = 0
  injectTimer = window.setInterval(() => {
    tries += 1
    injectDrive()
    if (tries > 20) {
      if (injectTimer) window.clearInterval(injectTimer)
      injectTimer = null
    }
  }, 500)

  const pane = doc.querySelector('.rb-pane') || doc.body
  if (observer) observer.disconnect()
  observer = new MutationObserver(() => injectDriveIntoOpenPane())
  observer.observe(pane, { childList: true, subtree: true })
}

function reload() { window.location.reload() }

onMounted(async () => {
  try {
    await loadFiles()
    frameSrc.value = await resolveFrameSrc()
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Unable to start Slides'
    loading.value = false
    return
  }
  // hide loader once frame is set; engine renders progressively
  setTimeout(() => { loading.value = false }, 300)
})

onBeforeUnmount(() => {
  if (observer) { try { observer.disconnect() } catch {} observer = null }
  if (injectTimer) { window.clearInterval(injectTimer); injectTimer = null }
})
</script>
