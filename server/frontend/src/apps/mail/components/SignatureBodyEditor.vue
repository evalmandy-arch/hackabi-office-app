<template>
	<div class="space-y-1.5">
		<div class="flex items-center justify-between gap-2">
			<label class="text-ink-gray-5 block text-xs">{{ __('Signature Body') }}</label>
			<!-- Two ways to edit one field: the rich editor for everyday use, and
			     the raw HTML the server stores (and the recipient receives), for
			     pasting a designed signature from the user's old provider. -->
			<div class="flex items-center gap-1">
				<Button
					size="sm"
					:variant="mode === 'visual' ? 'subtle' : 'ghost'"
					:label="__('Visual')"
					@click="mode = 'visual'"
				/>
				<Button
					size="sm"
					:variant="mode === 'html' ? 'subtle' : 'ghost'"
					:label="__('HTML')"
					@click="mode = 'html'"
				/>
			</div>
		</div>

		<TextEditor
			v-if="mode === 'visual'"
			editor-class="prose-sm min-h-[8rem] border rounded-b-6 border-t-0 p-2 max-w-none border-outline-gray-2"
			:extensions="[CustomParagraphExtension]"
			:fixed-menu="buttons"
			:placeholder="__('Write your signature here')"
			:content="modelValue"
			@change="(val: string) => (modelValue = val)"
		/>

		<div v-else class="space-y-1.5">
			<textarea
				v-model="modelValue"
				class="min-h-[8rem] w-full resize-y rounded-6 border border-outline-gray-2 bg-surface-base p-2 font-mono text-xs text-ink-gray-9 outline-none focus:border-outline-gray-4"
				spellcheck="false"
				autocapitalize="off"
				autocomplete="off"
			/>
			<p class="text-ink-gray-4 text-xs">
				{{
					__(
						'Raw HTML, exactly as recipients will see it. Links, images, tables and inline styles are allowed.',
					)
				}}
			</p>
		</div>
	</div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { Button } from 'frappe-ui'
import { TextEditor } from 'frappe-ui/experimental'

import { useTextEditorButtons } from '@/apps/mail/utils/composables'
import { CustomParagraphExtension } from '@/apps/mail/utils/text-editor'

const modelValue = defineModel<string>({ default: '' })

const { buttons } = useTextEditorButtons()

const mode = ref<'visual' | 'html'>('visual')

// A signature saved without markup (e.g. pasted plain text) has nothing to show
// in the rich editor until it is opened there; open in HTML so the user sees
// exactly what they saved. Purely cosmetic - the field is the same either way.
watch(
	modelValue,
	(value) => {
		if (value && !/<[a-z][\s\S]*>/i.test(value)) mode.value = 'html'
	},
	{ immediate: true },
)
</script>
