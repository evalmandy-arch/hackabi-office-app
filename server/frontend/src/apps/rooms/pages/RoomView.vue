<template>
  <!-- One room: its files, its discussion, its people. The files are a real
       Drive folder, so opening one goes to the same editor (/office) as Drive
       and edits the file in place. -->
  <div class="flex h-full min-h-0 flex-col bg-surface-base">
    <header class="border-b border-outline-gray-1 px-2 py-2">
      <div class="flex items-center gap-2">
        <button
          class="flex size-9 shrink-0 items-center justify-center rounded-3 text-ink-gray-7 hover:bg-surface-gray-2"
          aria-label="Back to rooms"
          @click="goBack"
        >
          <ArrowLeft class="size-5" />
        </button>
        <div class="min-w-0 flex-1">
          <h1 class="truncate text-lg-semibold text-ink-gray-9">
            {{ room?.title || 'Room' }}
          </h1>
          <p class="truncate text-p-sm text-ink-gray-5">
            <template v-if="room">
              {{ room.members }} member{{ room.members === 1 ? '' : 's' }} ·
              {{ room.files }} file{{ room.files === 1 ? '' : 's' }}
            </template>
            <template v-else>Loading…</template>
          </p>
        </div>
      </div>

      <p
        v-if="room?.description"
        class="mt-1 line-clamp-2 px-1 text-p-sm text-ink-gray-6"
      >
        {{ room.description }}
      </p>

      <div class="mt-2 flex gap-1 px-1" role="tablist">
        <button
          v-for="item in TABS"
          :key="item.id"
          class="rounded-3 px-3 py-1.5 text-p-sm"
          :class="
            tab === item.id
              ? 'bg-surface-gray-3 font-medium text-ink-gray-9'
              : 'text-ink-gray-6 hover:bg-surface-gray-2'
          "
          role="tab"
          :aria-selected="tab === item.id"
          @click="tab = item.id"
        >
          {{ item.label }}
        </button>
      </div>
    </header>

    <div
      v-if="offline"
      class="flex items-center gap-2 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-p-sm text-ink-amber-7"
    >
      <CloudOff class="size-4 shrink-0" />
      Offline — showing what was saved on this device. New files, uploads and
      messages are kept here and sent when the connection returns.
    </div>

    <div class="relative min-h-0 flex-1 overflow-y-auto">
      <div
        v-if="error"
        class="px-6 py-16 text-center text-p-base text-ink-gray-6"
      >
        {{ error }}
        <div>
          <Button class="mt-3" variant="outline" label="Try again" @click="load" />
        </div>
      </div>

      <!-- ------------------------------------------------------------------ -->
      <!-- Files                                                              -->
      <!-- ------------------------------------------------------------------ -->
      <template v-else-if="tab === 'files'">
        <div class="flex items-center gap-2 border-b border-outline-gray-1 px-4 py-2">
          <Button
            variant="solid"
            size="sm"
            :icon-left="Plus"
            label="New"
            @click="showNew = !showNew"
          />
          <Button
            variant="subtle"
            size="sm"
            :icon-left="UploadIcon"
            :loading="uploading"
            label="Upload"
            @click="chooseFile"
          />
          <input
            ref="picker"
            type="file"
            class="hidden"
            @change="uploadPicked"
          />
          <span class="ml-auto text-p-sm text-ink-gray-4">
            {{ allFiles.length }} item{{ allFiles.length === 1 ? '' : 's' }}
          </span>
        </div>

        <div
          v-if="showNew"
          class="flex gap-2 border-b border-outline-gray-1 bg-surface-gray-1 px-4 py-2"
        >
          <Button
            v-for="option in NEW_KINDS"
            :key="option.kind"
            variant="outline"
            size="sm"
            :icon-left="option.icon"
            :label="option.label"
            :loading="creatingKind === option.kind"
            @click="createFile(option.kind)"
          />
        </div>

        <div
          v-if="loading"
          class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
        >
          <Spinner class="size-4" />
          Loading files…
        </div>

        <div v-else-if="!allFiles.length" class="px-6 py-16 text-center">
          <FolderOpen class="mx-auto mb-3 size-8 text-ink-gray-4" />
          <p class="text-p-base text-ink-gray-6">This room is empty.</p>
          <p class="mt-1 text-p-sm text-ink-gray-5">
            Create a document or upload a file; everybody in the room can open
            it.
          </p>
        </div>

        <ul v-else>
          <li
            v-for="file in allFiles"
            :key="file.name"
            class="border-b border-outline-gray-1"
          >
            <button
              class="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-2 active:bg-surface-gray-3"
              @click="openFile(file)"
            >
              <CloudOff
                v-if="file.pending"
                class="size-5 shrink-0 text-ink-amber-7"
              />
              <component
                :is="iconFor(file)"
                v-else
                class="size-5 shrink-0 text-ink-gray-5"
              />
              <span class="min-w-0 flex-1">
                <span class="block truncate text-p-base text-ink-gray-8">
                  {{ file.file_name }}
                </span>
                <span
                  class="block text-p-sm"
                  :class="file.pending ? 'text-ink-amber-7' : 'text-ink-gray-5'"
                >
                  <template v-if="file.pending">{{ pendingLabel }}</template>
                  <template v-else>
                    {{ file.owner_name }} · {{ sizeText(file.file_size) }} ·
                    {{ timeText(file.modified) }}
                  </template>
                </span>
              </span>
            </button>
          </li>
        </ul>
      </template>

      <!-- ------------------------------------------------------------------ -->
      <!-- Discussion                                                         -->
      <!-- ------------------------------------------------------------------ -->
      <template v-else-if="tab === 'discussion'">
        <div
          v-if="loading"
          class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
        >
          <Spinner class="size-4" />
          Loading the discussion…
        </div>

        <div v-else-if="!messages.length" class="px-6 py-16 text-center">
          <MessageSquare class="mx-auto mb-3 size-8 text-ink-gray-4" />
          <p class="text-p-base text-ink-gray-6">No messages yet.</p>
          <p class="mt-1 text-p-sm text-ink-gray-5">
            Notes here sit beside the files, so nobody has to hunt for context.
          </p>
        </div>

        <ul v-else class="px-4 py-3">
          <li v-for="message in messages" :key="message.name" class="mb-4 flex gap-3">
            <span
              class="flex size-8 shrink-0 items-center justify-center rounded-full bg-surface-gray-3 text-p-sm font-medium text-ink-gray-7"
            >
              {{ initials(message.full_name) }}
            </span>
            <div class="min-w-0 flex-1">
              <div class="flex items-baseline gap-2">
                <span class="truncate text-p-sm font-medium text-ink-gray-9">
                  {{ message.is_me ? 'You' : message.full_name }}
                </span>
                <span
                  class="shrink-0 text-p-sm"
                  :class="message.pending ? 'text-ink-amber-7' : 'text-ink-gray-4'"
                >
                  {{ message.pending ? 'Waiting to send' : timeText(message.time) }}
                </span>
              </div>
              <!-- Escaped on the server before it is stored, so this is text
                   that keeps its line breaks and nothing else. -->
              <div
                class="mt-0.5 break-words text-p-base text-ink-gray-8"
                v-html="message.content"
              ></div>
            </div>
          </li>
        </ul>

        <div class="sticky bottom-0 border-t border-outline-gray-1 bg-surface-base p-3">
          <textarea
            v-model="draft"
            rows="2"
            maxlength="5000"
            placeholder="Write a message…"
            class="w-full resize-none rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9 outline-none focus:border-outline-gray-4"
            @keydown.enter.exact.prevent="send"
          ></textarea>
          <div class="mt-2 flex items-center justify-end gap-2">
            <span v-if="sendError" class="mr-auto text-p-sm text-ink-red-6">
              {{ sendError }}
            </span>
            <Button
              variant="solid"
              size="sm"
              :icon-left="Send"
              :loading="sending"
              label="Send"
              @click="send"
            />
          </div>
        </div>
      </template>

      <!-- ------------------------------------------------------------------ -->
      <!-- Members                                                            -->
      <!-- ------------------------------------------------------------------ -->
      <template v-else>
        <div v-if="canShare" class="border-b border-outline-gray-1 px-4 py-3">
          <label class="text-p-sm text-ink-gray-7" for="member-search">
            Add someone by name or email
          </label>
          <div class="mt-1 flex gap-2">
            <input
              id="member-search"
              v-model="memberQuery"
              type="text"
              autocomplete="off"
              placeholder="name@example.com"
              class="min-w-0 flex-1 rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9 outline-none focus:border-outline-gray-4"
              @input="searchPeople"
            />
            <Button
              variant="solid"
              size="sm"
              label="Add"
              :loading="adding"
              :disabled="!memberQuery.trim()"
              @click="addTypedMember"
            />
          </div>

          <ul v-if="suggestions.length" class="mt-2 overflow-hidden rounded-3 border border-outline-gray-1">
            <li v-for="person in suggestions" :key="person.user">
              <button
                class="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-surface-gray-2"
                @click="addMember(person.user)"
              >
                <span
                  class="flex size-7 shrink-0 items-center justify-center rounded-full bg-surface-gray-3 text-p-sm text-ink-gray-7"
                >
                  {{ initials(person.full_name || person.user) }}
                </span>
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-p-base text-ink-gray-8">
                    {{ person.full_name || person.user }}
                  </span>
                  <span class="block truncate text-p-sm text-ink-gray-5">
                    {{ person.user }}
                  </span>
                </span>
              </button>
            </li>
          </ul>

          <p v-if="memberError" class="mt-2 text-p-sm text-ink-red-6">
            {{ memberError }}
          </p>
        </div>

        <ul>
          <li
            v-for="member in room?.members_list || []"
            :key="member.user"
            class="flex items-center gap-3 border-b border-outline-gray-1 px-4 py-3"
          >
            <span
              class="flex size-9 shrink-0 items-center justify-center rounded-full bg-surface-gray-3 text-p-sm font-medium text-ink-gray-7"
            >
              {{ initials(member.full_name || member.user) }}
            </span>
            <span class="min-w-0 flex-1">
              <span class="block truncate text-p-base text-ink-gray-9">
                {{ member.full_name || member.user }}
                <span
                  v-if="member.is_owner"
                  class="ml-1 rounded-2 bg-surface-gray-2 px-1.5 py-0.5 text-p-sm text-ink-gray-6"
                >
                  Owner
                </span>
              </span>
              <span class="block truncate text-p-sm text-ink-gray-5">
                {{ member.user }}
              </span>
            </span>
            <button
              v-if="canShare && !member.is_owner"
              class="flex size-8 items-center justify-center rounded-3 text-ink-gray-5 hover:bg-surface-gray-2 hover:text-ink-red-6"
              :aria-label="`Remove ${member.full_name || member.user}`"
              @click="removeMember(member.user)"
            >
              <UserMinus class="size-4" />
            </button>
          </li>
        </ul>

        <div v-if="room?.is_owner" class="px-4 py-6">
          <Button variant="outline" label="Close room" @click="closeRoom" />
          <p class="mt-2 text-p-sm text-ink-gray-5">
            Closing hides the room. The folder and its files stay in Drive.
          </p>
        </div>
      </template>
    </div>

    <!-- Images are shown here rather than sent to the document server, which
         has no editor for them. Tapping the backdrop or Close returns to the
         room. -->
    <div
      v-if="preview"
      class="fixed inset-0 z-50 flex flex-col bg-black/90"
      @click.self="preview = null"
    >
      <div class="flex items-center gap-2 px-3 py-2 text-white">
        <span class="min-w-0 flex-1 truncate text-p-sm">{{ preview.name }}</span>
        <button
          class="rounded-3 px-3 py-1.5 text-p-sm hover:bg-white/10"
          @click="preview = null"
        >
          Close
        </button>
      </div>
      <div class="flex min-h-0 flex-1 items-center justify-center p-2">
        <img
          :src="preview.url"
          :alt="preview.name"
          class="max-h-full max-w-full object-contain"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Spinner, call, toast, useFileUpload, usePageMeta } from 'frappe-ui'
import {
  ArrowLeft,
  CloudOff,
  File as FileIcon,
  FileArchive,
  FileAudio,
  FileImage,
  FileText,
  FileVideo,
  FolderOpen,
  MessageSquare,
  Plus,
  Presentation,
  Send,
  Table,
  Upload as UploadIcon,
  UserMinus,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import { canOpenInOffice } from '@/apps/drive/utils/openInWriter'
import {
  PENDING_LABEL,
  callOffline,
  isNetworkError,
  onQueueChange,
  queueCount,
  queueUpload,
  queuedActions,
  sendOrQueue,
} from '@/utils/offline'
import {
  escapeHtml,
  initials,
  sizeText,
  timeText,
} from '@/apps/rooms/utils/format'

const TABS = [
  { id: 'files', label: 'Files' },
  { id: 'discussion', label: 'Discussion' },
  { id: 'members', label: 'Members' },
]

const NEW_KINDS = [
  { kind: 'docx', label: 'Document', icon: FileText },
  { kind: 'xlsx', label: 'Spreadsheet', icon: Table },
  { kind: 'pptx', label: 'Slides', icon: Presentation },
]

const route = useRoute()
const router = useRouter()

const room = ref(null)
const files = ref([])
// Uploads and new documents sitting in the outbox for this room.
const pendingFiles = ref([])
const messages = ref([])
const loading = ref(true)
const error = ref('')
const offline = ref(false)
const tab = ref('files')
const preview = ref(null)

const allFiles = computed(() => [...pendingFiles.value, ...files.value])
const pendingLabel = PENDING_LABEL

const showNew = ref(false)
const creatingKind = ref('')
const uploading = ref(false)
const picker = ref(null)
const uploader = useFileUpload()

const draft = ref('')
const sending = ref(false)
const sendError = ref('')
// True when a message is sitting in the outbox; the room reloads once the
// queue empties so the real, timestamped message replaces the pending one.
const hadQueued = ref(false)

const memberQuery = ref('')
const suggestions = ref([])
const adding = ref(false)
const memberError = ref('')
let searchTimer = null

const roomId = computed(() => String(route.params.roomId || ''))
const canShare = computed(() => !!room.value?.can_share)

usePageMeta(() =>
  appPageMeta(room.value?.title || 'Rooms', room.value?.title || 'Rooms'),
)

function messageOf(err, fallback) {
  return err?.messages?.[0] || err?.message || fallback
}

function goBack() {
  router.push({ name: 'rooms-home' })
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [detail, fileRows, messageRows] = await Promise.all([
      callOffline('suite.drive.api.rooms.get_room', { room: roomId.value }),
      callOffline('suite.drive.api.rooms.room_files', { room: roomId.value }),
      callOffline('suite.drive.api.rooms.room_messages', { room: roomId.value }),
    ])
    room.value = detail.data
    files.value = Array.isArray(fileRows.data) ? fileRows.data : []
    messages.value = Array.isArray(messageRows.data) ? messageRows.data : []
    offline.value = detail.offline || fileRows.offline || messageRows.offline
    await refreshPending()
  } catch (err) {
    offline.value = !!err?.offline
    error.value = messageOf(err, 'Could not open this room.')
  } finally {
    loading.value = false
  }
}

function labelForKind(kind) {
  return (
    { docx: 'New document', xlsx: 'New spreadsheet', pptx: 'New slides' }[
      kind
    ] || 'New file'
  )
}

/** Uploads and new documents this room is holding until the connection returns. */
async function refreshPending() {
  const folder = room.value?.folder
  if (!folder) {
    pendingFiles.value = []
    return
  }
  const jobs = await queuedActions()
  pendingFiles.value = jobs.flatMap((job) => {
    if (job.kind === 'upload' && job.parent === folder) {
      return [
        {
          name: `pending-${job.id}`,
          file_name: job.name,
          file_size: job.size || 0,
          mime_type: job.mime || '',
          pending: true,
        },
      ]
    }
    if (
      job.kind === 'call' &&
      job.method === 'suite.drive.api.office.create' &&
      job.params?.parent === folder
    ) {
      return [
        {
          name: `pending-${job.id}`,
          file_name: labelForKind(job.params?.kind),
          file_size: 0,
          mime_type: '',
          pending: true,
        },
      ]
    }
    return []
  })
}

function isImage(file) {
  const mime = String(file?.mime_type || '').toLowerCase()
  if (mime.startsWith('image/')) return true
  return /\.(png|jpe?g|gif|webp|bmp|svg|heic|heif|avif|tiff?)$/i.test(
    String(file?.file_name || ''),
  )
}

function downloadFile(file) {
  const link = document.createElement('a')
  link.href = file.file_url
  link.download = file.file_name || 'download'
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
}

function openFile(file) {
  if (file?.pending) {
    toast.info(PENDING_LABEL)
    return
  }
  if (!file?.name) return
  if (offline.value) {
    toast.info('Opening a file needs a connection. Try again when you are back online.')
    return
  }

  if (isImage(file) && file.file_url) {
    preview.value = { url: file.file_url, name: file.file_name }
    return
  }
  if (canOpenInOffice(file)) {
    window.location.assign('/office?file=' + encodeURIComponent(file.name))
    return
  }
  if (file.file_url) {
    // Archives, video, audio and anything else have no in-app viewer, so hand
    // them to Android's file handling rather than pretending to open them.
    downloadFile(file)
    return
  }
  toast.info('This file type has no preview. Download it to open it.')
}

function iconFor(file) {
  const name = String(file?.file_name || '').toLowerCase()
  const mime = String(file?.mime_type || '').toLowerCase()
  if (mime.startsWith('image/') || /\.(png|jpe?g|gif|webp|bmp|svg|heic|avif)$/.test(name)) {
    return FileImage
  }
  if (mime.startsWith('video/')) return FileVideo
  if (mime.startsWith('audio/')) return FileAudio
  if (/\.(zip|rar|7z|tar|gz|bz2)$/.test(name)) return FileArchive
  if (name.endsWith('.xlsx') || name.endsWith('.xls') || name.endsWith('.csv')) {
    return Table
  }
  if (name.endsWith('.pptx') || name.endsWith('.ppt')) return Presentation
  if (/\.[a-z0-9]+$/.test(name)) return FileText
  return FileIcon
}

async function createFile(kind) {
  if (creatingKind.value) return
  creatingKind.value = kind
  try {
    const result = await sendOrQueue(
      'suite.drive.api.office.create',
      { kind, parent: room.value?.folder },
      { label: labelForKind(kind) },
    )
    showNew.value = false

    if (result.queued) {
      hadQueued.value = true
      await refreshPending()
      toast.info(PENDING_LABEL)
      return
    }

    const created = result.data
    if (created?.url) {
      window.location.assign(created.url)
    } else if (created?.name) {
      openFile(created)
    }
  } catch (err) {
    toast.error(messageOf(err, 'Could not create the file.'))
  } finally {
    creatingKind.value = ''
  }
}

function chooseFile() {
  picker.value?.click()
}

async function uploadPicked(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || !room.value) return

  if (offline.value) {
    await queueUpload(file, { parent: room.value.folder, label: file.name })
    hadQueued.value = true
    await refreshPending()
    toast.info(`${file.name} is ${PENDING_LABEL.toLowerCase()}.`)
    return
  }

  uploading.value = true
  try {
    const uploaded = await new Promise((resolve, reject) => {
      uploader
        .upload(file, {
          private: true,
          params: {
            parent: room.value.folder,
            total_file_size: file.size,
            file_modified: file.lastModified,
          },
          upload_endpoint: '/api/method/suite.drive.api.files.upload_file',
        })
        .then(resolve)
        .catch(reject)
    })
    toast.success(`${file.name} uploaded`)
    await load()
    if (uploaded?.name) openFile(uploaded)
  } catch (err) {
    if (isNetworkError(err)) {
      await queueUpload(file, { parent: room.value.folder, label: file.name })
      hadQueued.value = true
      await refreshPending()
      toast.info(`${file.name} is ${PENDING_LABEL.toLowerCase()}.`)
    } else {
      toast.error(messageOf(err, 'Upload failed.'))
    }
  } finally {
    uploading.value = false
  }
}

async function send() {
  const content = draft.value.trim()
  if (!content || sending.value) return
  sending.value = true
  sendError.value = ''
  try {
    const result = await sendOrQueue(
      'suite.drive.api.rooms.post_message',
      { room: roomId.value, content },
      { label: content },
    )

    if (result.queued) {
      // Show it straight away, marked as waiting. The server has not seen it
      // yet, so escape the text here rather than trusting the stored HTML.
      messages.value.push({
        name: `pending-${Date.now()}`,
        content: escapeHtml(content).replace(/\n/g, '<br>'),
        full_name: 'You',
        is_me: true,
        time: '',
        pending: true,
      })
      hadQueued.value = true
      toast.info('Saved on this device — it will send when you are back online.')
    } else {
      messages.value.push(result.data)
      if (room.value) {
        room.value.messages = messages.value.length
        room.value.activity = result.data?.time
      }
    }

    draft.value = ''
    // Keep the newest message in view on a phone.
    requestAnimationFrame(() => {
      const scroller = document.querySelector('.overflow-y-auto')
      if (scroller) scroller.scrollTop = scroller.scrollHeight
    })
  } catch (err) {
    sendError.value = messageOf(err, 'Could not send that message.')
  } finally {
    sending.value = false
  }
}

function searchPeople() {
  clearTimeout(searchTimer)
  const query = memberQuery.value.trim()
  if (query.length < 2) {
    suggestions.value = []
    return
  }
  searchTimer = setTimeout(async () => {
    try {
      const rows = await call('suite.drive.api.rooms.search_users', { txt: query })
      suggestions.value = Array.isArray(rows) ? rows : []
    } catch {
      suggestions.value = []
    }
  }, 250)
}

async function addTypedMember() {
  const value = memberQuery.value.trim()
  if (!value) return
  await addMember(value)
}

async function addMember(user) {
  if (adding.value) return
  adding.value = true
  memberError.value = ''
  try {
    const result = await call('suite.drive.api.rooms.add_member', {
      room: roomId.value,
      email: user,
    })
    memberQuery.value = ''
    suggestions.value = []
    await refreshMembers()
    if (result?.added) {
      toast.success('Added to the room')
    } else {
      toast.info('Already in the room')
    }
  } catch (err) {
    memberError.value = messageOf(err, 'Could not add that person.')
  } finally {
    adding.value = false
  }
}

async function removeMember(user) {
  if (!window.confirm(`Remove ${user} from this room?`)) return
  try {
    await call('suite.drive.api.rooms.remove_member', {
      room: roomId.value,
      email: user,
    })
    await refreshMembers()
    toast.success('Removed')
  } catch (err) {
    toast.error(messageOf(err, 'Could not remove that person.'))
  }
}

async function refreshMembers() {
  const detail = await call('suite.drive.api.rooms.get_room', { room: roomId.value })
  room.value = detail
}

async function closeRoom() {
  if (!window.confirm('Close this room? The folder stays in Drive.')) return
  try {
    await call('suite.drive.api.rooms.close_room', { room: roomId.value })
    toast.success('Room closed')
    router.push({ name: 'rooms-home' })
  } catch (err) {
    toast.error(messageOf(err, 'Could not close the room.'))
  }
}

watch(roomId, (value) => {
  if (value) load()
})

let stopQueue = null

onMounted(async () => {
  await load()
  // Anything queued by an earlier visit sends on its own; when the outbox is
  // empty this room reloads so the pending bubbles become real messages.
  hadQueued.value = (await queueCount()) > 0
  stopQueue = onQueueChange((count) => {
    if (count === 0 && hadQueued.value) {
      hadQueued.value = false
      load()
    }
  })
})

onBeforeUnmount(() => {
  stopQueue?.()
  stopQueue = null
})
</script>
