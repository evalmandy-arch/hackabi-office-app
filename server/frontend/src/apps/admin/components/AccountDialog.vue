<template>
	<Dialog
		v-model:open="open"
		:dismissible="!saving"
		:show-close-button="!saving"
		v-bind="options"
	>
		<template #default>
			<div class="space-y-5" :aria-busy="saving">
				<div class="grid gap-4 sm:grid-cols-2">
					<FormControl
						v-model="form.full_name"
						:label="__('Full name')"
						:placeholder="__('Ada Lovelace')"
						variant="outline"
					/>
					<FormControl
						v-model="form.email"
						:label="__('Desk email')"
						:placeholder="mailDomain ? __('ada@{0}', [mailDomain]) : __('ada@example.com')"
						variant="outline"
						type="email"
						:disabled="isEdit"
					/>
				</div>

				<FormControl
					v-model="form.password"
					:label="isEdit ? __('New password (optional)') : __('Password (optional)')"
					:placeholder="__('Leave blank to send a reset link instead')"
					variant="outline"
					type="password"
				/>

				<div class="space-y-3 rounded-5 border border-outline-gray-1 p-3">
					<AdminToggle
						v-model="form.is_admin"
						:label="__('Desk Admin')"
						:description="__('Can open this Admin app and manage every account.')"
						:disabled="isProtected"
					/>
					<AdminToggle
						v-model="form.enabled"
						:label="__('Account enabled')"
						:description="__('Turning it off blocks sign-in and stops the mailbox.')"
						:disabled="isProtected"
					/>
					<AdminToggle
						v-if="!isEdit && mailConfigured"
						v-model="form.with_mailbox"
						:label="__('Create a mailbox')"
						:description="mailDomain ? __('Adds a mailbox on {0}.', [mailDomain]) : __('Adds a mailbox on this workspace mail domain.')"
					/>
				</div>

				<div class="space-y-2">
					<div class="flex items-center justify-between gap-2">
						<h3 class="text-sm font-medium text-ink-gray-8">{{ __('Apps') }}</h3>
						<div class="flex items-center gap-1">
							<Button
								size="sm"
								variant="ghost"
								:label="__('All')"
								@click="setAllApps(true)"
							/>
							<Button
								size="sm"
								variant="ghost"
								:label="__('None')"
								@click="setAllApps(false)"
							/>
						</div>
					</div>
					<p class="text-ink-gray-5 text-xs">
						{{
							__(
								'Every new account starts with everything switched on. Untick an app to close it for this person.',
							)
						}}
					</p>
					<div class="grid gap-2 sm:grid-cols-2">
						<label
							v-for="app in apps"
							:key="app.id"
							class="hover:border-outline-gray-3 flex cursor-pointer items-start gap-2 rounded-4 border border-outline-gray-1 px-3 py-2"
						>
							<input
								type="checkbox"
								class="mt-0.5 accent-[--surface-blue-5]"
								:checked="form.disabled_apps.indexOf(app.id) === -1"
								@change="toggleApp(app.id, ($event.target as HTMLInputElement).checked)"
							/>
							<span class="min-w-0">
								<span class="block text-sm text-ink-gray-8">{{ __(app.name) }}</span>
								<span class="text-ink-gray-5 block text-xs">{{ __(app.description) }}</span>
							</span>
						</label>
					</div>
				</div>

				<div class="grid gap-4 sm:grid-cols-2">
					<FormControl
						v-model="form.drive_quota_mb"
						:label="__('Drive space (MB)')"
						:description="__('0 means unlimited.')"
						variant="outline"
						type="number"
					/>
					<FormControl
						v-model="form.mail_quota_mb"
						:label="__('Mailbox space (MB)')"
						:description="__('0 means unlimited.')"
						variant="outline"
						type="number"
					/>
				</div>

				<FormControl
					v-model="form.notes"
					:label="__('Notes')"
					:placeholder="__('Anything the next admin should know')"
					variant="outline"
					type="textarea"
				/>

				<p v-if="error" class="text-p-sm text-ink-red-6">{{ error }}</p>
				<p v-if="createdMailError" class="text-p-sm text-ink-amber-7">
					{{ __('The account was created, but the mailbox was not: {0}', [createdMailError]) }}
				</p>
			</div>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Button, Dialog, FormControl, call } from 'frappe-ui'

import AdminToggle from '@/apps/admin/components/AdminToggle.vue'
import { raiseToast } from '@/apps/mail/utils'

interface DeskApp {
	id: string
	name: string
	description: string
}

interface DeskAccount {
	user: string
	email: string
	full_name: string
	enabled: boolean
	is_admin: boolean
	is_protected: boolean
	disabled_apps: string[]
	drive_quota_mb: number
	mail_quota_mb: number
	notes: string
}

const props = defineProps<{
	mode: 'create' | 'edit'
	account?: DeskAccount | null
	apps: DeskApp[]
	mailConfigured: boolean
	mailDomain?: string
}>()

const emit = defineEmits(['saved'])

const open = defineModel<boolean>({ default: false })

const saving = ref(false)
const error = ref('')
const createdMailError = ref('')

const isEdit = computed(() => props.mode === 'edit')
const isProtected = computed(() => !!props.account?.is_protected)

const blank = () => ({
	full_name: '',
	email: '',
	password: '',
	is_admin: false,
	enabled: true,
	with_mailbox: true,
	disabled_apps: [] as string[],
	drive_quota_mb: 0,
	mail_quota_mb: 0,
	notes: '',
})

const form = reactive(blank())

watch(open, (value) => {
	if (!value) return
	error.value = ''
	createdMailError.value = ''
	Object.assign(form, blank())
	if (props.account) {
		Object.assign(form, {
			full_name: props.account.full_name,
			email: props.account.email,
			is_admin: props.account.is_admin,
			enabled: props.account.enabled,
			disabled_apps: [...props.account.disabled_apps],
			drive_quota_mb: props.account.drive_quota_mb,
			mail_quota_mb: props.account.mail_quota_mb,
			notes: props.account.notes,
		})
	}
})

const options = computed(() => ({
	title: isEdit.value ? __('Edit account') : __('New account'),
	actions: [
		{
			label: isEdit.value ? __('Save changes') : __('Create account'),
			variant: 'solid' as const,
			loading: saving.value,
			disabled: saving.value,
			onClick: save,
		},
	],
}))

function toggleApp(id: string, allowed: boolean) {
	const next = new Set(form.disabled_apps)
	if (allowed) next.delete(id)
	else next.add(id)
	form.disabled_apps = [...next]
}

function setAllApps(allowed: boolean) {
	form.disabled_apps = allowed ? [] : props.apps.map((app) => app.id)
}

async function save() {
	if (saving.value) return
	error.value = ''
	createdMailError.value = ''

	if (!form.full_name.trim()) {
		error.value = __('A full name is required.')
		return
	}
	if (!isEdit.value && !form.email.trim()) {
		error.value = __('A desk email is required.')
		return
	}

	saving.value = true
	try {
		if (isEdit.value) {
			const payload: Record<string, unknown> = {
				email: form.email,
				disabled_apps: form.disabled_apps,
				drive_quota_mb: numeric(form.drive_quota_mb),
				mail_quota_mb: numeric(form.mail_quota_mb),
				notes: form.notes,
			}
			// The Administrator row is fixed: sending these would be refused.
			if (!isProtected.value) {
				payload.full_name = form.full_name
				payload.enabled = form.enabled
				payload.is_admin = form.is_admin
			}
			if (form.password) payload.password = form.password

			const row = await call('suite.suite_core.api.admin.update_account', payload)
			raiseToast(__('{0} updated.', [row.full_name || row.email]))
			emit('saved', row)
			open.value = false
		} else {
			const row = await call('suite.suite_core.api.admin.create_account', {
				email: form.email.trim().toLowerCase(),
				full_name: form.full_name.trim(),
				password: form.password || undefined,
				is_admin: form.is_admin,
				with_mailbox: form.with_mailbox,
				drive_quota_mb: numeric(form.drive_quota_mb),
				mail_quota_mb: numeric(form.mail_quota_mb),
			})
			if (row.mail_error) {
				createdMailError.value = row.mail_error
				raiseToast(__('Account created; the mailbox needs attention.'), 'warning')
			} else {
				raiseToast(__('{0} can sign in now.', [row.full_name || row.email]))
			}
			emit('saved', row)
			open.value = false
		}
	} catch (thrown) {
		error.value = messageOf(thrown)
	} finally {
		saving.value = false
	}
}

function numeric(value: unknown) {
	const number = Number(value)
	return Number.isFinite(number) && number > 0 ? Math.round(number) : 0
}

function messageOf(thrown: unknown) {
	const error = thrown as { messages?: string[]; message?: string }
	return error?.messages?.[0] || error?.message || __('Something went wrong. Try again.')
}
</script>
