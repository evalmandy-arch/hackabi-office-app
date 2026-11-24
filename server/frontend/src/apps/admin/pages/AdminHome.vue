<template>
	<!-- Admin: the workspace's own console. One list of desk accounts, the apps
	     each may open, and the two limits that matter (Drive and mailbox). -->
	<div class="flex h-full min-h-0 flex-col bg-surface-base">
		<header class="flex flex-wrap items-center gap-2 border-b border-outline-gray-1 px-4 py-3">
			<SuiteLogo :height="24" />
			<div class="min-w-0 flex-1">
				<h1 class="truncate text-lg-semibold text-ink-gray-9">{{ __('Admin') }}</h1>
				<p class="truncate text-p-sm text-ink-gray-5">{{ summary }}</p>
			</div>
			<Button
				variant="solid"
				:icon-left="Plus"
				:label="__('New account')"
				:disabled="loading"
				@click="openCreate"
			/>
		</header>

		<div class="min-h-0 flex-1 overflow-y-auto">
			<div
				v-if="loading"
				class="flex items-center justify-center gap-2 py-16 text-p-base text-ink-gray-5"
			>
				<Spinner class="size-4" />
				{{ __('Loading accounts.') }}
			</div>

			<div v-else-if="error" class="px-6 py-16 text-center">
				<p class="text-p-base text-ink-gray-6">{{ error }}</p>
				<Button class="mt-3" variant="outline" :icon-left="RefreshCw" :label="__('Try again')" @click="load" />
			</div>

			<template v-else>
				<div class="grid gap-3 px-4 py-3 sm:grid-cols-3">
					<div class="rounded-5 border border-outline-gray-1 px-4 py-3">
						<p class="text-ink-gray-5 text-xs">{{ __('Desk accounts') }}</p>
						<p class="text-lg-semibold text-ink-gray-9">{{ accounts.length }}</p>
					</div>
					<div class="rounded-5 border border-outline-gray-1 px-4 py-3">
						<p class="text-ink-gray-5 text-xs">{{ __('Desk Admins') }}</p>
						<p class="text-lg-semibold text-ink-gray-9">{{ adminCount }}</p>
					</div>
					<div class="rounded-5 border border-outline-gray-1 px-4 py-3">
						<p class="text-ink-gray-5 text-xs">{{ __('Drive space in use') }}</p>
						<p class="text-lg-semibold text-ink-gray-9">{{ formatSize(totalDriveUsed) }}</p>
					</div>
				</div>

				<p
					v-if="!mailConfigured"
					class="mx-4 mb-3 rounded-4 border border-outline-amber-1 bg-surface-amber-1 px-3 py-2 text-p-sm text-ink-amber-7"
				>
					{{
						__(
							'Mail administration is not configured on this site, so new accounts are created without a mailbox and mailbox limits are read-only.',
						)
					}}
				</p>

				<!-- Service-backed apps are part of the suite like the SPA apps:
				     their access switches are in the account dialog, and this is
				     where an admin sees whether the pinned service is actually up. -->
				<section v-if="services.length" class="px-4 pb-3">
					<h2 class="mb-2 text-sm-semibold text-ink-gray-8">{{ __('App services') }}</h2>
					<div class="grid gap-3 sm:grid-cols-2">
						<article
							v-for="service in services"
							:key="service.id"
							class="rounded-6 border border-outline-gray-1 bg-surface-base p-4"
						>
							<div class="flex items-start gap-3">
								<img :src="serviceLogo(service.id)" class="size-9 rounded-4" alt="" />
								<div class="min-w-0 flex-1">
									<div class="flex flex-wrap items-center gap-2">
										<p class="text-base-semibold text-ink-gray-9">{{ service.name }}</p>
										<span
											class="rounded-full px-2 py-0.5 text-xs"
											:class="statusClass(service.status)"
										>
											{{ service.status }}
										</span>
									</div>
									<p class="truncate text-p-sm text-ink-gray-5">{{ service.description }}</p>
								</div>
							</div>
							<div class="mt-3 flex flex-wrap items-center justify-between gap-2">
								<Button
									size="sm"
									variant="outline"
									:label="__('Open {0}', [service.name])"
									@click="openService(service)"
								/>
								<span class="text-xs text-ink-gray-5">
									{{ service.path }}
									<span v-if="!service.configured">· {{ __('keys not set') }}</span>
									<span v-else-if="!service.reachable">· {{ __('service offline') }}</span>
								</span>
							</div>
						</article>
					</div>
				</section>

				<div class="grid gap-3 px-4 pb-8 lg:grid-cols-2">
					<article
						v-for="account in accounts"
						:key="account.user"
						class="rounded-6 border border-outline-gray-1 bg-surface-base p-4"
					>
						<div class="flex items-start gap-3">
							<div
								class="flex size-10 shrink-0 items-center justify-center rounded-full bg-surface-gray-2 text-sm-semibold text-ink-gray-7"
							>
								{{ initials(account) }}
							</div>
							<div class="min-w-0 flex-1">
								<div class="flex flex-wrap items-center gap-1.5">
									<p class="truncate text-base-semibold text-ink-gray-9">
										{{ account.full_name || account.email }}
									</p>
									<span
										v-if="account.is_admin"
										class="rounded-full bg-surface-blue-2 px-2 py-0.5 text-xs text-ink-blue-link"
									>
										{{ __('Admin') }}
									</span>
									<span
										v-if="!account.enabled"
										class="rounded-full bg-surface-red-2 px-2 py-0.5 text-xs text-ink-red-6"
									>
										{{ __('Disabled') }}
									</span>
								</div>
								<p class="truncate text-p-sm text-ink-gray-5">{{ account.email }}</p>
								<p v-if="account.mail_address" class="truncate text-xs text-ink-gray-5">
									{{ __('Mailbox') }}: {{ account.mail_address }}
								</p>
							</div>
							<Switch
								v-if="!account.is_protected"
								:model-value="account.enabled"
								:disabled="busy === account.user"
								@update:modelValue="(value: boolean) => setEnabled(account, value)"
							/>
						</div>

						<div class="mt-3 grid gap-2 sm:grid-cols-3">
							<div class="rounded-4 bg-surface-gray-1 px-3 py-2">
								<p class="text-ink-gray-5 text-xs">{{ __('Apps') }}</p>
								<p class="text-sm text-ink-gray-8">
									{{ apps.filter((app) => !account.disabled_apps.includes(app.id)).length }}
									{{ __('of') }} {{ apps.length }}
								</p>
							</div>
							<div class="rounded-4 bg-surface-gray-1 px-3 py-2">
								<p class="text-ink-gray-5 text-xs">{{ __('Drive') }}</p>
								<p class="text-sm text-ink-gray-8">
									{{ formatSize(account.drive_used_mb) }}
									<span class="text-ink-gray-5">/ {{ limitText(account.drive_quota_mb) }}</span>
								</p>
							</div>
							<div class="rounded-4 bg-surface-gray-1 px-3 py-2">
								<p class="text-ink-gray-5 text-xs">{{ __('Mailbox') }}</p>
								<p v-if="account.mail_address" class="text-sm text-ink-gray-8">
									{{ formatSize(account.mail_used_mb) }}
									<span class="text-ink-gray-5">/ {{ limitText(account.mail_quota_mb) }}</span>
								</p>
								<p v-else class="text-sm text-ink-gray-5">{{ __('none') }}</p>
							</div>
						</div>

						<div class="mt-3 flex flex-wrap items-center justify-end gap-2">
							<Button
								size="sm"
								variant="subtle"
								:icon-left="Pencil"
								:label="__('Edit')"
								@click="openEdit(account)"
							/>
							<Button
								v-if="!account.is_protected"
								size="sm"
								variant="ghost"
								theme="red"
								:icon-left="Trash2"
								:label="__('Delete')"
								@click="askDelete(account)"
							/>
						</div>
					</article>
				</div>
			</template>
		</div>

		<AccountDialog
			v-model="showAccount"
			:mode="editing ? 'edit' : 'create'"
			:account="editing"
			:apps="apps"
			:mail-configured="mailConfigured"
			:mail-domain="mailDomain"
			@saved="onSaved"
		/>

		<Dialog v-model:open="showDelete" v-bind="deleteOptions">
			<div v-if="deleting" class="space-y-3">
				<p class="text-p-base text-ink-gray-8">
					{{
						__(
							'Delete {0}? They lose their desk sign-in, mailbox, app access and settings.',
							[deleting.full_name || deleting.email],
						)
					}}
				</p>
				<label class="flex items-center gap-2 text-p-sm text-ink-gray-7">
					<input v-model="deleteFiles" type="checkbox" class="accent-[--surface-blue-5]" />
					{{ __('Also delete the files they own in Drive') }}
				</label>
				<p class="text-ink-gray-5 text-xs">
					{{
						__(
							'Files left behind stay in Drive but are no longer owned by an account.',
						)
					}}
				</p>
				<p v-if="deleteError" class="text-p-sm text-ink-red-6">{{ deleteError }}</p>
			</div>
		</Dialog>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button, Dialog, Spinner, Switch, call, toast, usePageMeta } from 'frappe-ui'
import { Pencil, Plus, RefreshCw, Trash2 } from 'lucide-vue-next'

import duetLogo from '@/assets/app-logos/duet.svg'
import signudocLogo from '@/assets/app-logos/signudoc.svg'
import { appPageMeta } from '@/utils/documentTitle'
import SuiteLogo from '@/components/SuiteLogo.vue'
import AccountDialog from '@/apps/admin/components/AccountDialog.vue'

interface DeskApp {
	id: string
	name: string
	description: string
}

interface AppService {
	id: string
	name: string
	path: string
	description: string
	configured: boolean
	reachable: boolean
	status: 'Ready' | 'Needs setup' | 'Offline'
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
	drive_used_mb: number
	mail_address: string
	mail_quota_mb: number
	mail_used_mb: number
	notes: string
}

const loading = ref(true)
const error = ref('')
const apps = ref<DeskApp[]>([])
const accounts = ref<DeskAccount[]>([])
const services = ref<AppService[]>([])
const mailConfigured = ref(false)
const mailDomain = ref('')

const showAccount = ref(false)
const editing = ref<DeskAccount | null>(null)
const busy = ref('')

const showDelete = ref(false)
const deleting = ref<DeskAccount | null>(null)
const deleteFiles = ref(false)
const deleteError = ref('')
const deletingNow = ref(false)

usePageMeta(() => appPageMeta(__('Admin'), __('Admin')))

const adminCount = computed(() => accounts.value.filter((account) => account.is_admin).length)
const totalDriveUsed = computed(() =>
	accounts.value.reduce((total, account) => total + (account.drive_used_mb || 0), 0),
)
const summary = computed(() => {
	if (loading.value) return __('Loading.')
	const count = accounts.value.length
	return count === 1 ? __('1 account') : __('{0} accounts', [count])
})

async function load() {
	loading.value = true
	error.value = ''
	try {
		const data = await call('suite.suite_core.api.admin.get_overview')
		apps.value = data.apps || []
		accounts.value = data.accounts || []
		mailConfigured.value = !!data.mail_configured
		mailDomain.value = (data.mail_domain as string) || ''
		try {
			services.value = (await call('suite.suite_core.api.admin.get_app_services')) || []
		} catch {
			// Service status is informational: the accounts console still works
			// when a service is down or the probe is blocked.
			services.value = []
		}
	} catch (thrown) {
		error.value = messageOf(thrown)
	} finally {
		loading.value = false
	}
}

function serviceLogo(id: string): string {
	return id === 'duet' ? duetLogo : signudocLogo
}

function statusClass(status: AppService['status']): string {
	if (status === 'Ready') return 'bg-surface-green-1 text-ink-green-7'
	if (status === 'Needs setup') return 'bg-surface-amber-1 text-ink-amber-7'
	return 'bg-surface-gray-2 text-ink-gray-7'
}

function openService(service: AppService) {
	window.location.assign(service.path)
}

function openCreate() {
	editing.value = null
	showAccount.value = true
}

function openEdit(account: DeskAccount) {
	editing.value = account
	showAccount.value = true
}

function onSaved() {
	load()
}

async function setEnabled(account: DeskAccount, enabled: boolean) {
	busy.value = account.user
	try {
		await call('suite.suite_core.api.admin.update_account', {
			email: account.email,
			enabled,
		})
		account.enabled = enabled
		toast.success(enabled ? __('{0} enabled.', [account.full_name]) : __('{0} disabled.', [account.full_name]))
	} catch (thrown) {
		toast.error(messageOf(thrown))
	} finally {
		busy.value = ''
	}
}

function askDelete(account: DeskAccount) {
	deleting.value = account
	deleteFiles.value = false
	deleteError.value = ''
	showDelete.value = true
}

async function confirmDelete() {
	if (!deleting.value || deletingNow.value) return
	deletingNow.value = true
	deleteError.value = ''
	try {
		await call('suite.suite_core.api.admin.delete_account', {
			email: deleting.value.email,
			delete_files: deleteFiles.value,
		})
		toast.success(__('{0} deleted.', [deleting.value.full_name || deleting.value.email]))
		showDelete.value = false
		await load()
	} catch (thrown) {
		deleteError.value = messageOf(thrown)
	} finally {
		deletingNow.value = false
	}
}

const deleteOptions = computed(() => ({
	title: __('Delete account'),
	actions: [
		{
			label: __('Delete account'),
			variant: 'solid' as const,
			theme: 'red' as const,
			loading: deletingNow.value,
			onClick: confirmDelete,
		},
	],
}))

function initials(account: DeskAccount) {
	const source = (account.full_name || account.email || '?').trim()
	const parts = source.split(/\s+/).filter(Boolean)
	const letters = parts.length > 1 ? parts[0][0] + parts[1][0] : source.slice(0, 2)
	return letters.toUpperCase()
}

function formatSize(mb?: number) {
	const value = Number(mb) || 0
	if (value >= 1024) return `${round(value / 1024)} GB`
	return `${round(value)} MB`
}

function limitText(mb?: number) {
	return Number(mb) > 0 ? formatSize(mb) : __('Unlimited')
}

function round(value: number) {
	return Math.round(value * 10) / 10
}

function messageOf(thrown: unknown) {
	const error = thrown as { messages?: string[]; message?: string }
	return error?.messages?.[0] || error?.message || __('Something went wrong. Try again.')
}

onMounted(load)
</script>
