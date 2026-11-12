<template>
	<!-- Connected accounts: the person's other mailboxes (Gmail, Yahoo, Outlook,
	     any IMAP/SMTP webmail), read and sent from here. The desk mailbox keeps
	     working exactly as before - this is a second, deliberate door. -->
	<div class="flex h-full min-h-0 flex-col bg-surface-base">
		<header
			class="flex flex-wrap items-center gap-2 border-b border-outline-gray-1 px-4 py-3"
		>
			<SuiteLogo :height="24" class="sm:hidden" />
			<div class="min-w-0 flex-1">
				<h1 class="truncate text-lg-semibold text-ink-gray-9">{{ __('Connected') }}</h1>
				<p class="truncate text-p-sm text-ink-gray-5">{{ summary }}</p>
			</div>
			<Button
				v-if="selected"
				variant="subtle"
				:icon-left="Mails"
				:label="__('New message')"
				@click="openCompose"
			/>
			<Button
				v-if="selected"
				:tooltip="__('Edit this account')"
				variant="ghost"
				:icon="Settings"
				@click="selectedAccount && edit(selectedAccount)"
			/>
			<Button
				variant="outline"
				size="md"
				:icon-left="RefreshCw"
				:label="__('Sync')"
				:loading="syncing"
				:disabled="!selected"
				@click="syncNow"
			/>
			<Button
				variant="solid"
				:icon-left="Plus"
				:label="__('Add account')"
				@click="openAdd"
			/>
		</header>

		<div v-if="error" class="border-b border-outline-red-1 bg-surface-red-1 px-4 py-2 text-p-sm text-ink-red-6">
			{{ error }}
		</div>

		<div class="flex min-h-0 flex-1">
			<!-- Accounts -->
			<aside
				class="flex w-full max-w-none flex-col border-r border-outline-gray-1 sm:w-72 lg:w-80 shrink-0"
				:class="selectedMessage ? 'hidden sm:flex' : 'flex'"
			>
				<div v-if="!accounts.length" class="px-6 py-16 text-center">
					<Inbox class="mx-auto size-8 text-ink-gray-3" />
					<p class="mt-4 text-base-semibold text-ink-gray-8">{{ __('No account yet') }}</p>
					<p class="mt-1 text-p-sm text-ink-gray-5">
						{{
							__(
								'Link a Gmail, Yahoo, Outlook or webmail mailbox and read it right here, alongside your desk mail.',
							)
						}}
					</p>
					<Button class="mt-4" variant="solid" :icon-left="Plus" :label="__('Add account')" @click="openAdd" />
				</div>

				<div v-else class="min-h-0 flex-1 overflow-y-auto">
					<button
						v-for="account in accounts"
						:key="account.name"
						class="flex w-full items-start gap-3 border-b border-outline-gray-1 px-4 py-3 text-left transition-colors"
						:class="
							selected === account.name
								? 'bg-surface-blue-1'
								: 'hover:bg-surface-gray-1'
						"
						@click="selectAccount(account)"
					>
						<div
							class="flex size-9 shrink-0 items-center justify-center rounded-md text-xs-semibold text-white"
							:style="{ backgroundColor: providerColor(account.provider) }"
						>
							{{ providerInitial(account.provider) }}
						</div>
						<div class="min-w-0 flex-1">
							<div class="flex items-center justify-between gap-2">
								<p class="truncate text-sm-semibold text-ink-gray-8">{{ account.label }}</p>
								<span
									v-if="account.last_error"
									class="shrink-0 rounded-full bg-surface-red-2 px-1.5 py-0.5 text-[10px] text-ink-red-6"
									:title="account.last_error"
								>
									{{ __('Needs attention') }}
								</span>
							</div>
							<p class="truncate text-xs text-ink-gray-5">{{ account.email_address }}</p>
							<p class="mt-0.5 text-[11px] text-ink-gray-4">{{ syncLine(account) }}</p>
						</div>
					</button>
				</div>

				<!-- Message list of the selected account -->
				<div v-if="selected" class="flex min-h-0 flex-1 flex-col border-t border-outline-gray-1">
					<div class="border-b border-outline-gray-1 p-2">
						<div class="flex items-center gap-2">
							<FormControl
								v-model="search"
								:placeholder="__('Search subject, sender or body')"
								variant="outline"
								class="flex-1"
								@keydown.enter="loadMessages(1)"
							/>
							<Button variant="subtle" :icon="Search" @click="loadMessages(1)" />
						</div>
					</div>
					<div v-if="messagesLoading" class="flex items-center justify-center gap-2 py-16 text-p-sm text-ink-gray-5">
						<Spinner class="size-4" />{{ __('Loading.') }}
					</div>
					<div v-else-if="!messages.length" class="px-6 py-12 text-center text-p-sm text-ink-gray-5">
						{{ __('No messages match yet. Try Sync.') }}
					</div>
					<div v-else class="min-h-0 flex-1 overflow-y-auto">
						<button
							v-for="message in messages"
							:key="message.name"
							class="flex w-full items-start gap-3 border-b border-outline-gray-1 px-4 py-3 text-left transition-colors"
							:class="selectedMessage?.name === message.name ? 'bg-surface-gray-2' : 'hover:bg-surface-gray-1'"
							@click="openMessage(message)"
						>
							<span
								class="mt-1.5 size-2 shrink-0 rounded-full"
								:class="message.seen ? 'bg-transparent' : 'bg-surface-blue-5'"
							/>
							<span class="min-w-0 flex-1">
								<span class="flex items-baseline justify-between gap-2">
									<span
										class="truncate text-sm"
										:class="message.seen ? 'text-ink-gray-7' : 'font-semibold text-ink-gray-9'"
									>
										{{ message.from_name || message.from_address }}
									</span>
									<span class="shrink-0 text-xs text-ink-gray-4">{{ dateShort(message.date) }}</span>
								</span>
								<span class="block truncate text-xs" :class="message.seen ? 'text-ink-gray-6' : 'text-ink-gray-8'">
									{{ message.subject }}
								</span>
								<span class="block truncate text-[11px] text-ink-gray-4">{{ message.snippet }}</span>
							</span>
						</button>
						<div v-if="messagesHasMore" class="p-2">
							<Button class="w-full" variant="ghost" :label="__('Load more')" :loading="messagesLoadingMore" @click="loadMore" />
						</div>
					</div>
				</div>
			</aside>

			<!-- Reader -->
			<div
				class="min-w-0 flex-1 flex-col"
				:class="selectedMessage ? 'flex' : 'hidden sm:flex'"
			>
				<div v-if="!selectedMessage" class="flex flex-1 flex-col items-center justify-center px-8 text-center">
					<Mails class="mx-auto size-8 text-ink-gray-3" />
					<p class="mt-4 text-base-semibold text-ink-gray-8">{{ __('Pick a message') }}</p>
					<p class="mt-1 max-w-sm text-p-sm text-ink-gray-5">
						{{ __('Read it here; sending and replying go out through the account itself.') }}
					</p>
				</div>
				<template v-else>
					<div class="flex flex-wrap items-start gap-3 border-b border-outline-gray-1 px-4 py-3">
						<button class="sm:hidden" :aria-label="__('Back')" @click="selectedMessage = null">
							<ArrowLeft class="size-5 text-ink-gray-7" />
						</button>
						<div class="min-w-0 flex-1">
							<h2 class="text-base-semibold text-ink-gray-9">{{ selectedMessage.headers?.subject }}</h2>
							<p class="mt-0.5 text-p-sm text-ink-gray-6">
								{{ selectedMessage.headers?.from_name }}
								<span class="text-ink-gray-4">&lt;{{ selectedMessage.headers?.from_address }}&gt;</span>
							</p>
							<p class="text-xs text-ink-gray-4">
								{{ dateLong(selectedMessage.headers?.date) }}
								<template v-if="selectedMessage.headers?.to?.length">
									· {{ __('To') }} {{ selectedMessage.headers.to.map((p) => p.email).join(', ') }}
								</template>
							</p>
						</div>
						<div class="flex items-center gap-1.5">
							<Button variant="subtle" size="sm" :icon-left="Reply" :label="__('Reply')" @click="replyTo(selectedMessage)" />
							<Button variant="subtle" size="sm" :icon-left="Mails" :label="__('Forward')" @click="forwardMessage(selectedMessage)" />
							<Button variant="ghost" size="sm" :icon-left="selectedMessage.seen ? Mail : MailOpen" :label="selectedMessage.seen ? __('Mark unread') : __('Mark read')" @click="toggleSeen(selectedMessage)" />
							<Button variant="ghost" size="sm" :icon="Star" :class="{ 'text-ink-amber-6': selectedMessage.flagged }" @click="toggleFlagged(selectedMessage)" />
						</div>
					</div>

					<div class="min-h-0 flex-1 overflow-y-auto bg-surface-base">
						<div v-if="messageLoading" class="flex items-center justify-center gap-2 py-16 text-p-sm text-ink-gray-5">
							<Spinner class="size-4" />{{ __('Opening.') }}
						</div>
						<div v-else-if="messageError" class="px-6 py-16 text-center text-p-sm text-ink-red-6">{{ messageError }}</div>
						<iframe
							v-else-if="selectedMessage.html"
							class="h-full w-full border-0 bg-white"
							:srcdoc="selectedMessage.html"
							sandbox=""
							title="message"
							referrerpolicy="no-referrer"
						/>
						<pre
							v-else
							class="whitespace-pre-wrap px-6 py-4 font-sans text-sm text-ink-gray-8"
						>{{ selectedMessage.text }}</pre>
					</div>

					<div v-if="selectedMessage.attachments?.length" class="flex flex-wrap items-center gap-2 border-t border-outline-gray-1 px-4 py-2">
						<Paperclip class="size-4 text-ink-gray-5" />
						<span class="text-p-sm text-ink-gray-7">{{ selectedMessage.attachments.length }} {{ __('attachment(s)') }}</span>
						<span v-for="file in selectedMessage.attachments" :key="file.name" class="rounded-4 bg-surface-gray-2 px-2 py-1 text-xs text-ink-gray-7">
							{{ file.name }} ({{ sizeText(file.size) }})
						</span>
					</div>
				</template>
			</div>
		</div>

		<!-- Account dialog -->
		<Dialog v-model:open="showAccountDialog" v-bind="accountDialogOptions">
			<div class="space-y-4">
				<FormControl
					v-model="form.label"
					:label="__('Name')"
					:placeholder="__('Personal Gmail')"
					variant="outline"
				/>

				<div class="grid gap-2 sm:grid-cols-4">
					<button
						v-for="preset in presets"
						:key="preset.id"
						class="rounded-5 border px-3 py-2 text-left transition-colors"
						:class="form.provider === preset.id ? 'border-surface-blue-5 bg-surface-blue-1' : 'border-outline-gray-1 hover:border-outline-gray-3'"
						@click="applyPreset(preset)"
					>
						<span class="block text-sm text-ink-gray-8">{{ preset.name }}</span>
					</button>
				</div>

				<p v-if="currentPreset?.help" class="text-p-sm text-ink-gray-5">{{ currentPreset.help }}</p>
				<p v-if="currentPreset?.needs_oauth2" class="rounded-4 border border-outline-amber-1 bg-surface-amber-1 px-3 py-2 text-p-sm text-ink-amber-7">
					{{ __('Outlook needs OAuth2: register an app in the Microsoft identity platform and paste a refresh token below.') }}
				</p>

				<div class="grid gap-4 sm:grid-cols-2">
					<FormControl
						v-model="form.email_address"
						:label="__('Email address')"
						:placeholder="__('you@example.com')"
						type="email"
						variant="outline"
					/>
					<FormControl
						v-model="form.display_name"
						:label="__('Display name (optional)')"
						variant="outline"
					/>
				</div>

				<div class="grid gap-4 sm:grid-cols-2">
					<FormControl
						v-model="form.imap_host"
						:label="__('IMAP host')"
						variant="outline"
					/>
					<FormControl
						v-model="form.imap_port"
						:label="__('IMAP port')"
						type="number"
						variant="outline"
					/>
				</div>
				<div class="grid gap-4 sm:grid-cols-2">
					<FormControl
						v-model="form.smtp_host"
						:label="__('SMTP host')"
						variant="outline"
					/>
					<FormControl
						v-model="form.smtp_port"
						:label="__('SMTP port')"
						type="number"
						variant="outline"
					/>
				</div>

				<div v-if="form.oauth2" class="grid gap-4 sm:grid-cols-2">
					<FormControl
						v-model="form.oauth_client_id"
						:label="__('OAuth2 client ID')"
						variant="outline"
					/>
					<FormControl
						v-model="form.oauth_client_secret"
						:label="__('OAuth2 client secret')"
						type="password"
						variant="outline"
					/>
					<FormControl
						v-model="form.oauth_refresh_token"
						class="sm:col-span-2"
						:label="__('Refresh token')"
						type="password"
						variant="outline"
					/>
				</div>
				<FormControl
					v-else
					v-model="form.password"
					:label="editingAccount ? __('App password (leave blank to keep the stored one)') : __('App password')"
					type="password"
					variant="outline"
				/>

				<div class="flex items-center justify-between gap-3">
					<AdminToggle
						v-model="form.oauth2"
						:label="__('Use OAuth2')"
						:description="__('For providers that no longer accept an app password.')"
					/>
					<Button
						v-if="editingAccount"
						variant="ghost"
						theme="red"
						:icon-left="Trash2"
						:label="__('Remove')"
						@click="removeAccount(editingAccount)"
					/>
				</div>

				<p v-if="accountFormError" class="text-p-sm text-ink-red-6">{{ accountFormError }}</p>
			</div>
		</Dialog>

		<!-- Compose dialog -->
		<Dialog v-model:open="showCompose" v-bind="composeOptions">
			<div class="space-y-4">
				<FormControl
					v-model="compose.to"
					:label="__('To')"
					:placeholder="__('name@example.com, other@example.com')"
					variant="outline"
				/>
				<FormControl
					v-model="compose.cc"
					:label="__('Cc (optional)')"
					variant="outline"
				/>
				<FormControl
					v-model="compose.subject"
					:label="__('Subject')"
					variant="outline"
				/>
				<div class="space-y-1.5">
					<label class="text-ink-gray-5 block text-xs">{{ __('Message') }}</label>
					<textarea
						v-model="compose.body"
						class="min-h-[12rem] w-full resize-y rounded-6 border border-outline-gray-2 bg-surface-base p-3 text-sm text-ink-gray-9 outline-none focus:border-outline-gray-4"
						:placeholder="__('Write your message.')"
					/>
					<p class="text-[11px] text-ink-gray-4">
						{{ __('Plain text for now. It is sent from {0}, through that provider.', [selectedLabel]) }}
					</p>
				</div>
				<p v-if="composeError" class="text-p-sm text-ink-red-6">{{ composeError }}</p>
			</div>
		</Dialog>
	</div>
</template>

<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from 'vue'
import {
	Button,
	Dialog,
	FormControl,
	Spinner,
	call,
	toast,
	usePageMeta,
} from 'frappe-ui'
import {
	ArrowLeft,
	Inbox,
	Mail,
	MailOpen,
	Mails,
	Paperclip,
	Plus,
	RefreshCw,
	Reply,
	Search,
	Settings,
	Star,
	Trash2,
} from 'lucide-vue-next'

import { appPageMeta } from '@/utils/documentTitle'
import SuiteLogo from '@/components/SuiteLogo.vue'
import AdminToggle from '@/apps/admin/components/AdminToggle.vue'

interface ConnectedAccount {
	name: string
	label: string
	provider: 'gmail' | 'yahoo' | 'outlook' | 'webmail' | 'custom'
	email_address: string
	display_name?: string
	enabled: boolean
	last_sync?: string | null
	last_error?: string | null
	message_count?: number
	imap_host?: string
	smtp_host?: string
}

interface ConnectedMessage {
	name: string
	account: string
	folder: string
	uid: number
	from_name?: string
	from_address?: string
	to_addresses?: string
	subject: string
	snippet?: string
	date: string
	size?: number
	seen: boolean
	flagged: boolean
}

interface OpenedMessage extends Partial<ConnectedMessage> {
	account?: string
	folder?: string
	uid?: number
	headers?: {
		subject: string
		from_name: string
		from_address: string
		to?: { email: string; name: string }[]
		date?: string
		message_id?: string
	}
	html?: string
	text?: string
	attachments?: { name: string; mime: string; size: number }[]
}

const accounts = ref<ConnectedAccount[]>([])
const selected = ref<string | null>(null)
const messages = ref<ConnectedMessage[]>([])
const search = ref('')
const messagesLoading = ref(false)
const messagesLoadingMore = ref(false)
const messagesPage = ref(1)
const messagesTotal = ref(0)
const messagesFolder = ref('INBOX')
const error = ref('')

const selectedMessage = ref<OpenedMessage | null>(null)
const messageLoading = ref(false)
const messageError = ref('')

const showAccountDialog = ref(false)
const accountFormError = ref('')
const editingAccount = ref<ConnectedAccount | null>(null)
const accountSaving = ref(false)
const presets = ref<{ id: string; name: string; imap_host: string; imap_port: number; imap_ssl: boolean; smtp_host: string; smtp_port: number; smtp_ssl: boolean; help: string; needs_app_password?: boolean; needs_oauth2?: boolean }[]>([])
const form = ref(blankForm())

const showCompose = ref(false)
const compose = ref({ to: '', cc: '', subject: '', body: '' })
const composeError = ref('')
const composeSending = ref(false)
const inReplyTo = ref('')

const syncing = ref(false)

const selectedAccount = computed(
	() => accounts.value.find((account) => account.name === selected.value) || null,
)

const selectedLabel = computed(() => selectedAccount.value?.label || '')

const summary = computed(() => {
	if (!accounts.value.length) return __('Your other mailboxes, in one place.')
	return __('{0} account(s) connected', [accounts.value.length])
})

const messagesHasMore = computed(() => messages.value.length < messagesTotal.value)

const currentPreset = computed(() =>
	presets.value.find((preset) => preset.id === form.value.provider),
)

usePageMeta(() => appPageMeta(__('Connected'), __('Mail')))

async function loadAccounts() {
	try {
		accounts.value = await call('suite.mail.api.connected.list_accounts')
	} catch (thrown) {
		error.value = messageOf(thrown)
	}
}

async function loadPresets() {
	try {
		presets.value = await call('suite.mail.api.connected.presets')
	} catch {
		presets.value = []
	}
}

function blankForm() {
	return {
		label: '',
		provider: 'gmail',
		email_address: '',
		display_name: '',
		username: '',
		password: '',
		imap_host: '',
		imap_port: 993,
		imap_ssl: true,
		smtp_host: '',
		smtp_port: 465,
		smtp_ssl: true,
		oauth2: false,
		oauth_client_id: '',
		oauth_client_secret: '',
		oauth_refresh_token: '',
	}
}

function applyPreset(preset: { id: string; imap_host: string; imap_port: number; imap_ssl: boolean; smtp_host: string; smtp_port: number; smtp_ssl: boolean; needs_oauth2?: boolean }) {
	form.value.provider = preset.id
	form.value.imap_host = preset.imap_host
	form.value.imap_port = preset.imap_port
	form.value.imap_ssl = preset.imap_ssl
	form.value.smtp_host = preset.smtp_host
	form.value.smtp_port = preset.smtp_port
	form.value.smtp_ssl = preset.smtp_ssl
	form.value.oauth2 = !!preset.needs_oauth2
}

function openAdd() {
	editingAccount.value = null
	accountFormError.value = ''
	form.value = blankForm()
	const preset = presets.value.find((item) => item.id === 'gmail')
	if (preset) applyPreset(preset)
	showAccountDialog.value = true
}

function edit(account: ConnectedAccount) {
	editingAccount.value = account
	accountFormError.value = ''
	Object.assign(form.value, blankForm(), {
		label: account.label,
		provider: account.provider,
		email_address: account.email_address,
		display_name: account.display_name,
		imap_host: account.imap_host || '',
		smtp_host: account.smtp_host || '',
	})
	showAccountDialog.value = true
}

const accountDialogOptions = computed(() => ({
	title: editingAccount.value ? __('Edit account') : __('Connect an account'),
	actions: [
		{
			label: __('Save & test'),
			variant: 'solid' as const,
			theme: 'blue' as const,
			loading: accountSaving.value,
			onClick: saveAccount,
		},
	],
}))

async function saveAccount() {
	if (accountSaving.value) return
	accountFormError.value = ''
	accountSaving.value = true
	try {
		const params: Record<string, unknown> = { ...form.value }
		if (editingAccount.value) params.name = editingAccount.value.name
		// A blank password on edit means "keep what is stored".
		const saved = await call('suite.mail.api.connected.save_account', params)
		toast.success(__('{0} is connected.', [saved.label]))
		showAccountDialog.value = false
		await loadAccounts()
		selectAccount(accounts.value.find((a) => a.name === saved.name) || null)
	} catch (thrown) {
		accountFormError.value = messageOf(thrown)
	} finally {
		accountSaving.value = false
	}
}

async function removeAccount(account: ConnectedAccount) {
	try {
		await call('suite.mail.api.connected.delete_account', { name: account.name })
		showAccountDialog.value = false
		accounts.value = accounts.value.filter((item) => item.name !== account.name)
		if (selected.value === account.name) {
			selected.value = null
			selectedMessage.value = null
			messages.value = []
		}
		toast.success(__('{0} removed.', [account.label]))
	} catch (thrown) {
		toast.error(messageOf(thrown))
	}
}

function selectAccount(account: ConnectedAccount | string | null) {
	const name = typeof account === 'string' ? account : account?.name ?? null
	selected.value = name
	selectedMessage.value = null
	messages.value = []
	messagesPage.value = 1
	messagesTotal.value = 0
	if (name) loadMessages(1)
}

async function loadMessages(page: number) {
	if (!selected.value) return
	const isMore = page > 1
	if (isMore) messagesLoadingMore.value = true
	else messagesLoading.value = true
	error.value = ''
	try {
		const data = await call('suite.mail.api.connected.list_messages', {
			account: selected.value,
			folder: messagesFolder.value,
			page,
			search: search.value.trim(),
		})
		const items = (data?.items || []) as ConnectedMessage[]
		messagesPage.value = page
		messagesTotal.value = Number(data?.total || 0)
		messages.value = isMore ? [...messages.value, ...items] : items
	} catch (thrown) {
		error.value = messageOf(thrown)
		if (!isMore) messages.value = []
	} finally {
		messagesLoading.value = false
		messagesLoadingMore.value = false
	}
}

function loadMore() {
	loadMessages(messagesPage.value + 1)
}

async function openMessage(message: ConnectedMessage) {
	selectedMessage.value = { ...message }
	messageLoading.value = true
	messageError.value = ''
	try {
		const opened = await call('suite.mail.api.connected.get_message', {
			account: selected.value,
			folder: message.folder || messagesFolder.value,
			uid: message.uid,
		})
		selectedMessage.value = { ...message, ...opened, seen: true }
		const index = messages.value.findIndex((item) => item.name === message.name)
		if (index !== -1) messages.value[index] = { ...messages.value[index], seen: true }
	} catch (thrown) {
		messageError.value = messageOf(thrown)
	} finally {
		messageLoading.value = false
	}
}

async function toggleSeen(message: OpenedMessage) {
	if (!message.folder || !message.uid) return
	const next = !message.seen
	try {
		await call('suite.mail.api.connected.set_flag', {
			account: selected.value,
			folder: message.folder,
			uid: message.uid,
			flag: 'seen',
			enabled: next,
		})
		if (selectedMessage.value) selectedMessage.value.seen = next
		const index = messages.value.findIndex((item) => item.name === message.name)
		if (index !== -1) messages.value[index] = { ...messages.value[index], seen: next }
	} catch (thrown) {
		toast.error(messageOf(thrown))
	}
}

async function toggleFlagged(message: OpenedMessage) {
	if (!message.folder || !message.uid) return
	const next = !message.flagged
	try {
		await call('suite.mail.api.connected.set_flag', {
			account: selected.value,
			folder: message.folder,
			uid: message.uid,
			flag: 'flagged',
			enabled: next,
		})
		if (selectedMessage.value) selectedMessage.value.flagged = next
		const index = messages.value.findIndex((item) => item.name === message.name)
		if (index !== -1) messages.value[index] = { ...messages.value[index], flagged: next }
	} catch (thrown) {
		toast.error(messageOf(thrown))
	}
}

async function syncNow() {
	if (!selected.value) return
	syncing.value = true
	error.value = ''
	try {
		const result = await call('suite.mail.api.connected.sync', { name: selected.value })
		toast.success(__('Synced {0} new message(s).', [result?.synced ?? 0]))
		await Promise.all([loadAccounts(), loadMessages(1)])
	} catch (thrown) {
		error.value = messageOf(thrown)
	} finally {
		syncing.value = false
	}
}

function replyTo(message: OpenedMessage) {
	inReplyTo.value = message.headers?.message_id || ''
	compose.value = {
		to: message.headers?.from_address || '',
		cc: '',
		subject: (message.headers?.subject || '').startsWith('Re:')
			? message.headers?.subject || ''
			: `Re: ${message.headers?.subject || ''}`,
		body: '',
	}
	composeError.value = ''
	showCompose.value = true
}

function forwardMessage(message: OpenedMessage) {
	inReplyTo.value = ''
	compose.value = {
		to: '',
		cc: '',
		subject: (message.headers?.subject || '').startsWith('Fwd:')
			? message.headers?.subject || ''
			: `Fwd: ${message.headers?.subject || ''}`,
		body: `\n\n---------- Forwarded message ----------\nFrom: ${message.headers?.from_address || ''}\nDate: ${message.headers?.date || ''}\nSubject: ${message.headers?.subject || ''}\n\n${message.text || ''}`,
	}
	composeError.value = ''
	showCompose.value = true
}

function openCompose() {
	inReplyTo.value = ''
	compose.value = { to: '', cc: '', subject: '', body: '' }
	composeError.value = ''
	showCompose.value = true
}

const composeOptions = computed(() => ({
	title: __('New message'),
	actions: [
		{
			label: __('Send'),
			variant: 'solid' as const,
			loading: composeSending.value,
			onClick: sendCompose,
		},
	],
}))

async function sendCompose() {
	if (composeSending.value) return
	composeError.value = ''
	if (!compose.value.to.trim()) {
		composeError.value = __('At least one recipient is required.')
		return
	}
	if (!compose.value.body.trim()) {
		composeError.value = __('A message body is required.')
		return
	}
	composeSending.value = true
	try {
		await call('suite.mail.api.connected.send', {
			account: selected.value,
			to: compose.value.to,
			cc: compose.value.cc,
			subject: compose.value.subject,
			text: compose.value.body,
			in_reply_to: inReplyTo.value,
		})
		toast.success(__('Sent from {0}.', [selectedLabel.value]))
		showCompose.value = false
	} catch (thrown) {
		composeError.value = messageOf(thrown)
	} finally {
		composeSending.value = false
	}
}

function syncLine(account: ConnectedAccount) {
	if (account.last_error) return __('Last sync failed: {0}', [account.last_error])
	if (!account.last_sync) return __('Not synced yet')
	return __('Synced {0}', [formatDateTime(account.last_sync)])
}

function formatDateTime(value?: string | null) {
	if (!value) return ''
	const date = new Date(value)
	if (Number.isNaN(date.getTime())) return String(value)
	return date.toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

function dateShort(value?: string | null) {
	if (!value) return ''
	const date = new Date(value)
	if (Number.isNaN(date.getTime())) return ''
	const today = new Date()
	if (date.toDateString() === today.toDateString()) {
		return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
	}
	return date.toLocaleDateString([], { day: 'numeric', month: 'short' })
}

function dateLong(value?: string | null) {
	if (!value) return ''
	const date = new Date(value)
	if (Number.isNaN(date.getTime())) return String(value)
	return date.toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function sizeText(size?: number) {
	const bytes = Number(size) || 0
	if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
	if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`
	return `${bytes} B`
}

function providerInitial(provider: string) {
	return { gmail: 'G', yahoo: 'Y', outlook: 'O', webmail: 'W', custom: 'C' }[provider] || '@'
}

function providerColor(provider: string) {
	return (
		{ gmail: '#d93025', yahoo: '#6001d2', outlook: '#0364b8', webmail: '#1e5fa8', custom: '#d9a441' }[provider] ||
		'#1e5fa8'
	)
}

function messageOf(thrown: unknown) {
	const error = thrown as { messages?: string[]; message?: string }
	return error?.messages?.[0] || error?.message || __('Something went wrong. Try again.')
}

watch(selected, (value) => {
	if (!value) {
		messages.value = []
		selectedMessage.value = null
	}
})

onMounted(() => {
	loadAccounts()
	loadPresets()
})
</script>
