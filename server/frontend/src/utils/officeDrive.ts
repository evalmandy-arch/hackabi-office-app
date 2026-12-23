import { useFileUpload } from 'frappe-ui'
import { onBeforeUnmount, ref } from 'vue'

import { getMethodCached } from '@/utils/get'

/** One row as returned by suite.drive.api.office.list_files. */
export interface OfficeDriveFile {
	name: string
	file_name: string
	file_size?: number
	modified?: string
	mime_type?: string
	folder?: string
	owner?: string
}

type Editor = 'writer' | 'present' | 'sheets' | 'pdf'

/**
 * The formats an engine can actually open. `list_files` deliberately returns a
 * wider kind (word/cell/slide) than the editor understands, so each Open page
 * narrows it here instead of offering rows that fail on open.
 */
const CONFIG: Record<Editor, {
	kind: string
	accept: string
	pattern: RegExp
	noun: string
}> = {
	writer: { kind: 'word', accept: '.docx,.docm', pattern: /\.(docx|docm)$/i, noun: 'document' },
	present: { kind: 'slide', accept: '.pptx,.pptm', pattern: /\.(pptx|pptm)$/i, noun: 'presentation' },
	sheets: { kind: 'cell', accept: '.xlsx,.xlsm', pattern: /\.(xlsx|xlsm)$/i, noun: 'spreadsheet' },
	pdf: { kind: 'pdf', accept: '.pdf', pattern: /\.pdf$/i, noun: 'PDF' },
}

const SYNC_INTERVAL_MS = 10_000

/**
 * Drive is the single store. An Open page always lists the files this user may
 * read, and refreshes them while mounted so work added in Drive (another tab,
 * a phone, an upload) appears without reloading the editor.
 */
export function useOfficeDriveList(editor: Editor) {
	const config = CONFIG[editor]
	const files = ref<OfficeDriveFile[]>([])
	const loading = ref(false)
	let timer: number | null = null
	let inFlight = false

	async function refresh(): Promise<void> {
		if (inFlight) return
		inFlight = true
		loading.value = true
		try {
			const rows = await getMethodCached<OfficeDriveFile[]>(
				'suite.drive.api.office.list_files',
				{ kind: config.kind, limit: 200 },
			)
			files.value = (Array.isArray(rows) ? rows : []).filter((row) =>
				config.pattern.test(String(row?.file_name || row?.name || '')),
			)
		} catch {
			files.value = []
		} finally {
			loading.value = false
			inFlight = false
		}
	}

	function stopAutoSync(): void {
		if (timer !== null) window.clearInterval(timer)
		timer = null
		window.removeEventListener('focus', onFocus)
		window.removeEventListener('online', onOnline)
	}

	function onFocus(): void { void refresh() }
	function onOnline(): void { void refresh() }

	function startAutoSync(): void {
		stopAutoSync()
		timer = window.setInterval(() => { void refresh() }, SYNC_INTERVAL_MS)
		window.addEventListener('focus', onFocus)
		window.addEventListener('online', onOnline)
	}

	onBeforeUnmount(stopAutoSync)

	return { config, files, loading, refresh, startAutoSync, stopAutoSync }
}

/**
 * "Open from this device" uploads the picked file into Drive first, then hands
 * it to the caller. Feeding bytes straight into an engine would leave Save and
 * New pointing at nothing (or overwrite the wrong Drive file); upload keeps
 * one authoritative copy and makes the file appear in every editor's Open list.
 */
export function useOfficeDeviceOpen(editor: Editor, onOpened: (file: OfficeDriveFile) => void) {
	const config = CONFIG[editor]
	const uploader = useFileUpload()
	const uploading = ref(false)

	async function openFromDevice(picked: File | undefined): Promise<void> {
		if (!picked) return
		uploading.value = true
		try {
			const uploaded = await uploader.upload(picked, {
				private: true,
				params: { total_file_size: picked.size, file_modified: picked.lastModified },
				upload_endpoint: '/api/method/suite.drive.api.files.upload_file',
			}) as { name?: string; file_name?: string } | undefined
			const name = String(uploaded?.file_name || picked.name)
			if (!uploaded?.name || !config.pattern.test(name)) {
				throw new Error(`Choose a ${config.noun} file (${config.accept}).`)
			}
			onOpened({ name: uploaded.name, file_name: name })
		} finally {
			uploading.value = false
		}
	}

	return { accept: config.accept, uploading, openFromDevice }
}
