<template>
	<Dialog v-if="signature?.doc" v-model:open="show" v-bind="addSignatureOptions">
		<template #default>
			<div class="space-y-4">
				<FormControl
					v-model="signature.doc.signature_name"
					:label="__('Signature Name')"
					:placeholder="__('Work signature')"
					variant="outline"
				/>
				<SignatureBodyEditor v-model="signature.doc.html_body" />
			</div>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Dialog, FormControl, createDocumentResource } from 'frappe-ui'

import SignatureBodyEditor from '@/apps/mail/components/SignatureBodyEditor.vue'
import { raiseToast } from '@/apps/mail/utils'

const show = defineModel<boolean>()

const { signatureID } = defineProps<{ signatureID: string }>()

const emit = defineEmits(['reloadSignatures'])

const signature = ref()

const getSignature = () =>
	createDocumentResource({
		doctype: 'Mail Signature',
		name: signatureID,
		setValue: {
			onSuccess: () => {
				show.value = false
				raiseToast(__('Signature updated.'))
				emit('reloadSignatures')
			},
			onError: (error) => {
				raiseToast(error.messages[0], 'error')
				signature.value.reload()
			},
		},
	})

const addSignatureOptions = computed(() => ({
	title: __('Edit Signature'),
	actions: [
		{
			label: __('Save'),
			variant: 'solid',
			disabled: !signature.value.doc.signature_name || !signature.value.doc.html_body,
			onClick: () => {
				signature.value.save.submit()
				show.value = false
			},
		},
	],
}))

watch(
	show,
	(val) => {
		if (val) signature.value = getSignature()
	},
	{ immediate: true },
)
</script>
