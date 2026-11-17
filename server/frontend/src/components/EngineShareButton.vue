<template>
  <Button variant="subtle" title="Share this file" @click="open = true">Share</Button>

  <Dialog v-model:open="open" size="lg">
    <template #title>
      <div class="text-xl-semibold text-ink-gray-8">Share · {{ fileName }}</div>
    </template>
    <template #default>
      <div class="space-y-5">
        <div v-if="loadError" class="text-sm text-ink-red-6">{{ loadError }}</div>

        <div>
          <div class="mb-1 text-sm text-ink-gray-5">General access</div>
          <Select
            v-model="generalLevel"
            variant="outline"
            :options="generalOptions"
            :disabled="generalLoading"
            @update:model-value="onGeneralChange"
          />
          <div class="mt-1 text-xs text-ink-gray-5">
            Sharing is per-person at this site: accounts you have invited can open the file.
            “Everyone can read” opens it to every signed-in account on the site.
          </div>
        </div>

        <div>
          <div class="mb-1 text-sm text-ink-gray-5">People with access</div>
          <div v-if="membersLoading" class="text-sm text-ink-gray-6">Loading…</div>
          <div v-else-if="members.length === 0" class="text-sm text-ink-gray-6">
            Only you can open this file.
          </div>
          <ul v-else class="max-h-48 space-y-2 overflow-y-auto">
            <li
              v-for="member in members"
              :key="member.key"
              class="flex items-center justify-between gap-3"
            >
              <div class="min-w-0">
                <div class="truncate text-sm text-ink-gray-8">{{ member.label }}</div>
                <div class="truncate text-xs text-ink-gray-5">{{ member.roleLabel }}</div>
              </div>
              <Button
                variant="subtle"
                class="shrink-0 text-ink-red-6"
                @click="removeMember(member)"
              >Remove</Button>
            </li>
          </ul>
        </div>

        <form class="flex items-end gap-2" @submit.prevent="grantPerson">
          <div class="min-w-0 flex-1">
            <div class="mb-1 text-sm text-ink-gray-5">Add people</div>
            <TextInput
              v-model="invite"
              placeholder="email@example.com"
              type="text"
              list="share-user-options"
              autocomplete="off"
            />
            <datalist id="share-user-options">
              <option v-for="user in directory" :key="user.value" :value="user.value">{{ user.label }}</option>
            </datalist>
          </div>
          <Select v-model="inviteRole" variant="outline" :options="roleOptions" class="w-36 shrink-0" />
          <Button variant="solid" type="submit" :loading="inviting">Invite</Button>
        </form>

        <div class="flex items-center justify-between gap-3 rounded-4 bg-surface-gray-1 px-3 py-2">
          <div class="min-w-0">
            <div class="text-sm text-ink-gray-8">Link</div>
            <div class="truncate text-xs text-ink-gray-5">{{ pageUrl }}</div>
          </div>
          <Button variant="outline" class="shrink-0" @click="copyLink">{{ copied ? 'Copied' : 'Copy' }}</Button>
        </div>
      </div>
    </template>
    <template #actions>
      <Button variant="solid" @click="open = false">Done</Button>
    </template>
  </Dialog>
</template>

<script setup>
import { Button, Dialog, Select, TextInput, call, toast } from 'frappe-ui'
import { computed, onMounted, ref, watch } from 'vue'

/**
 * Share semantics are Drive's: nothing here invents a link token or a public
 * URL, it reuses the same `files.update_access` permission rows the Drive
 * Share dialog writes. “Everyone” means every account on this site.
 */
const props = defineProps({
  file: { type: String, required: true },
  fileName: { type: String, default: '' },
})

const open = ref(false)
const generalLevel = ref('restricted')
const generalLoading = ref(false)
const membersLoading = ref(false)
const members = ref([])
const invite = ref('')
const inviteRole = ref('view')
const inviting = ref(false)
const loadError = ref('')
const copied = ref(false)
const directory = ref([])

const pageUrl = computed(() => window.location.href)

const generalOptions = [
  { value: 'restricted', label: 'Restricted' },
  { value: 'everyone-view', label: 'Everyone at this site can read' },
  { value: 'everyone-edit', label: 'Everyone at this site can edit' },
]

const roleOptions = [
  { value: 'view', label: 'Can view' },
  { value: 'edit', label: 'Can edit' },
]

const normalizeMembers = (rows) =>
  (Array.isArray(rows) ? rows : []).map((row) => {
    const id = row.user || row.email || row.name || ''
    const canEdit = !!row.write
    return {
      key: id,
      user: id,
      label: row.full_name?.trim() ? `${row.full_name.trim()} (${id})` : id,
      roleLabel: canEdit ? 'Can edit' : canEdit === false && row.upload ? 'Can upload' : 'Can view',
      write: canEdit,
    }
  })

async function refresh() {
  loadError.value = ''
  generalLoading.value = true
  membersLoading.value = true
  try {
    const [access, rows] = await Promise.all([
      call('suite.drive.api.permissions.get_general_access', { entity: props.file }),
      call('suite.drive.api.permissions.get_shared_with_list', { entity: props.file }).catch(() => []),
    ])
    members.value = normalizeMembers(rows)
    if (access && access.read) {
      generalLevel.value = access.write || access.upload ? 'everyone-edit' : 'everyone-view'
    } else {
      generalLevel.value = 'restricted'
    }
  } catch (cause) {
    loadError.value = cause?.messages?.[0] || cause?.message || 'Could not load who has access.'
  } finally {
    generalLoading.value = false
    membersLoading.value = false
  }
}

watch(open, (isOpen) => {
  if (isOpen) refresh()
})

onMounted(() => {
  call('suite.drive.api.product.get_users')
    .then((rows) => {
      directory.value = (Array.isArray(rows) ? rows : [])
        .map((row) => ({
          value: row.name || row.email || '',
          label: row.full_name?.trim() ? `${row.full_name.trim()} (${row.name || row.email})` : String(row.name || row.email),
        }))
        .filter((row) => row.value)
    })
    .catch(() => {
      directory.value = []
    })
})

async function setGeneral(level) {
  const params = { entity_name: props.file }
  if (level === 'restricted') {
    await call('suite.drive.api.files.update_access', { ...params, user: '$GENERAL', method: 'unshare' })
  } else if (level === 'everyone-view') {
    await call('suite.drive.api.files.update_access', { ...params, user: '$GENERAL', method: 'share', read: 1, comment: 1, share: 1, write: 0, upload: 0 })
  } else {
    await call('suite.drive.api.files.update_access', { ...params, user: '$GENERAL', method: 'share', read: 1, comment: 1, share: 1, write: 1, upload: 1 })
  }
}

async function onGeneralChange(value) {
  const previous = generalLevel.value
  try {
    await setGeneral(value)
    generalLevel.value = value
    toast.success('Sharing updated')
    refresh()
  } catch (cause) {
    generalLevel.value = previous
    toast.error(cause?.messages?.[0] || cause?.message || 'Could not change general access.')
  }
}

async function grantPerson() {
  const user = invite.value.trim()
  if (!user || inviting.value) return
  inviting.value = true
  const canEdit = inviteRole.value === 'edit'
  try {
    await call('suite.drive.api.files.update_access', {
      entity_name: props.file,
      user,
      method: 'share',
      read: 1,
      comment: 1,
      share: 1,
      write: canEdit ? 1 : 0,
      upload: canEdit ? 1 : 0,
    })
    invite.value = ''
    toast.success('Invitation granted')
    refresh()
  } catch (cause) {
    toast.error(cause?.messages?.[0] || cause?.message || 'Could not share the file.')
  } finally {
    inviting.value = false
  }
}

async function removeMember(member) {
  try {
    await call('suite.drive.api.files.update_access', {
      entity_name: props.file,
      user: member.user,
      method: 'unshare',
    })
    toast.success('Access removed')
    refresh()
  } catch (cause) {
    toast.error(cause?.messages?.[0] || cause?.message || 'Could not remove access.')
  }
}

async function copyLink() {
  try {
    await navigator.clipboard.writeText(pageUrl.value)
    copied.value = true
    toast.success('Link copied')
  } catch {
    copied.value = false
  }
}
</script>
