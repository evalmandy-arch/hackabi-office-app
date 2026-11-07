<template>
  <!-- Rooms: shared folders with people and a discussion, drawn from the same
       Drive and the same accounts as every other app. A room is a Drive folder
       you can open from Drive too; this screen is the convenient door. -->
  <div class="flex h-full min-h-0 flex-col bg-surface-base">
    <header
      class="flex flex-wrap items-center gap-2 border-b border-outline-gray-1 px-4 py-3"
    >
      <SuiteLogo :height="24" />
      <div class="min-w-0 flex-1">
        <h1 class="truncate text-lg-semibold text-ink-gray-9">Rooms</h1>
        <p class="truncate text-p-sm text-ink-gray-5">{{ summary }}</p>
      </div>
      <Button
        variant="solid"
        :icon-left="Plus"
        label="New room"
        @click="openCreate"
      />
    </header>

    <div
      v-if="offline"
      class="flex items-center gap-2 border-b border-outline-amber-1 bg-surface-amber-1 px-4 py-2 text-p-sm text-ink-amber-7"
    >
      <CloudOff class="size-4 shrink-0" />
      Offline — showing the last saved list. Anything you create is kept on this
      device and sent when the connection returns.
    </div>

    <div class="min-h-0 flex-1 overflow-y-auto">
      <div
        v-if="loading"
        class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
      >
        <Spinner class="size-4" />
        Loading rooms…
      </div>

      <div v-else-if="error" class="px-6 py-16 text-center">
        <p class="text-p-base text-ink-gray-6">{{ error }}</p>
        <Button
          class="mt-3"
          variant="outline"
          :icon-left="RefreshCw"
          label="Try again"
          @click="load"
        />
      </div>

      <div v-else-if="!allRooms.length" class="px-6 py-16 text-center">
        <Users class="mx-auto mb-3 size-8 text-ink-gray-4" />
        <p class="text-p-base text-ink-gray-6">No rooms yet.</p>
        <p class="mt-1 text-p-sm text-ink-gray-5">
          A room is a folder you share with people, with the discussion beside
          it.
        </p>
        <Button
          class="mt-4"
          variant="solid"
          :icon-left="Plus"
          label="Create a room"
          @click="openCreate"
        />
      </div>

      <ul v-else>
        <li
          v-for="room in allRooms"
          :key="room.name"
          class="border-b border-outline-gray-1"
        >
          <button
            class="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-gray-2 active:bg-surface-gray-3"
            :class="room.pending ? 'cursor-default' : ''"
            @click="openRoom(room)"
          >
            <span
              class="flex size-10 shrink-0 items-center justify-center rounded-3 bg-surface-gray-2 text-ink-gray-6"
            >
              <CloudOff v-if="room.pending" class="size-5 text-ink-amber-7" />
              <Folder v-else class="size-5" />
            </span>
            <span class="min-w-0 flex-1">
              <span class="block truncate text-p-base font-medium text-ink-gray-9">
                {{ room.title }}
              </span>
              <span
                v-if="room.description"
                class="block truncate text-p-sm text-ink-gray-5"
              >
                {{ room.description }}
              </span>
              <span
                class="block text-p-sm"
                :class="room.pending ? 'text-ink-amber-7' : 'text-ink-gray-5'"
              >
                <template v-if="room.pending">{{ pendingLabel }}</template>
                <template v-else>
                  {{ room.files }} file{{ room.files === 1 ? '' : 's' }} ·
                  {{ room.members }} member{{ room.members === 1 ? '' : 's' }} ·
                  {{ timeText(room.activity) }}
                </template>
              </span>
            </span>
            <ChevronRight
              v-if="!room.pending"
              class="size-4 shrink-0 text-ink-gray-4"
            />
          </button>
        </li>
      </ul>
    </div>

    <!-- New room. A plain overlay rather than a dialog library: it works the
         same on a phone, and there is nothing to get wrong inside it. -->
    <div
      v-if="creating"
      class="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-6"
      @click.self="closeCreate"
    >
      <div
        class="w-full max-w-lg rounded-t-4 bg-surface-base p-5 shadow-xl sm:rounded-4"
      >
        <h2 class="text-lg-semibold text-ink-gray-9">New room</h2>
        <p class="mt-1 text-p-sm text-ink-gray-5">
          Everyone you add can open the files and join the discussion.
        </p>

        <label class="mt-4 block text-p-sm text-ink-gray-7" for="room-title">
          Name
        </label>
        <input
          id="room-title"
          ref="titleInput"
          v-model="newTitle"
          type="text"
          maxlength="140"
          placeholder="Design team"
          class="mt-1 w-full rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9 outline-none focus:border-outline-gray-4"
          @keydown.enter.prevent="create"
        />

        <label class="mt-3 block text-p-sm text-ink-gray-7" for="room-desc">
          Description <span class="text-ink-gray-4">(optional)</span>
        </label>
        <textarea
          id="room-desc"
          v-model="newDescription"
          rows="2"
          maxlength="1000"
          placeholder="What this room is for"
          class="mt-1 w-full resize-none rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9 outline-none focus:border-outline-gray-4"
        ></textarea>

        <p v-if="createError" class="mt-3 text-p-sm text-ink-red-6">
          {{ createError }}
        </p>

        <div class="mt-5 flex justify-end gap-2">
          <Button variant="subtle" label="Cancel" @click="closeCreate" />
          <Button
            variant="solid"
            :loading="saving"
            label="Create room"
            @click="create"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Button, Spinner, toast, usePageMeta } from 'frappe-ui'
import {
  ChevronRight,
  CloudOff,
  Folder,
  Plus,
  RefreshCw,
  Users,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import SuiteLogo from '@/components/SuiteLogo.vue'
import {
  PENDING_LABEL,
  callOffline,
  onQueueChange,
  queueCount,
  queuedActions,
  sendOrQueue,
} from '@/utils/offline'
import { timeText } from '@/apps/rooms/utils/format'

const router = useRouter()

const rooms = ref([])
// Rooms created while offline: they have no server name yet, so they are shown
// from the outbox until the queue drains and the real room can be loaded.
const pending = ref([])
const loading = ref(true)
const error = ref('')
const offline = ref(false)
const creating = ref(false)
const saving = ref(false)
const createError = ref('')
const newTitle = ref('')
const newDescription = ref('')
const titleInput = ref(null)
const hadQueued = ref(false)

const allRooms = computed(() => [...pending.value, ...rooms.value])
const pendingLabel = PENDING_LABEL

const summary = computed(() => {
  if (loading.value) return 'Loading…'
  const count = allRooms.value.length
  if (!count) return 'No rooms yet'
  return `${count} room${count === 1 ? '' : 's'}`
})

usePageMeta(() => appPageMeta('Rooms', 'Rooms'))

function messageOf(err, fallback) {
  return err?.messages?.[0] || err?.message || fallback
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await callOffline('suite.drive.api.rooms.list_rooms')
    rooms.value = Array.isArray(result.data) ? result.data : []
    offline.value = result.offline
    await refreshPending()
  } catch (err) {
    offline.value = !!err?.offline
    error.value = messageOf(err, 'Could not load your rooms.')
  } finally {
    loading.value = false
  }
}

/** Rooms sitting in the outbox, shown until they have a real server name. */
async function refreshPending() {
  const jobs = await queuedActions()
  pending.value = jobs
    .filter(
      (job) =>
        job.kind === 'call' &&
        job.method === 'suite.drive.api.rooms.create_room',
    )
    .map((job) => ({
      name: `pending-${job.id}`,
      title: job.params?.title || 'New room',
      description: job.params?.description || '',
      files: 0,
      members: 1,
      activity: '',
      pending: true,
    }))
}

function openRoom(room) {
  if (room.pending) {
    toast.info(PENDING_LABEL)
    return
  }
  router.push({ name: 'rooms-room', params: { roomId: room.name } })
}

function openCreate() {
  newTitle.value = ''
  newDescription.value = ''
  createError.value = ''
  creating.value = true
  nextTick(() => titleInput.value?.focus())
}

function closeCreate() {
  if (saving.value) return
  creating.value = false
}

async function create() {
  if (saving.value) return
  const title = newTitle.value.trim()
  if (!title) {
    createError.value = 'Give the room a name.'
    titleInput.value?.focus()
    return
  }

  saving.value = true
  createError.value = ''
  try {
    const result = await sendOrQueue(
      'suite.drive.api.rooms.create_room',
      {
        title,
        description: newDescription.value.trim(),
      },
      { label: title },
    )

    if (result.queued) {
      hadQueued.value = true
      pending.value.unshift({
        name: `pending-${Date.now()}`,
        title,
        description: newDescription.value.trim(),
        files: 0,
        members: 1,
        activity: '',
        pending: true,
      })
      creating.value = false
      toast.info(PENDING_LABEL)
      return
    }

    creating.value = false
    if (result.data?.name) {
      router.push({
        name: 'rooms-room',
        params: { roomId: result.data.name },
      })
    } else {
      await load()
    }
  } catch (err) {
    createError.value = messageOf(err, 'Could not create the room.')
  } finally {
    saving.value = false
  }
}

let stopQueue = null

onMounted(async () => {
  await load()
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
