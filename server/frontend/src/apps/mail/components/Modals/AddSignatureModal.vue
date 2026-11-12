<template>
	<Dialog v-model:open="show" v-bind="addSignatureOptions">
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
import { computed, inject, reactive, watch } from 'vue'
import { Dialog, FormControl, useNewDoc } from 'frappe-ui'

import SignatureBodyEditor from '@/apps/mail/components/SignatureBodyEditor.vue'
import { raiseToast } from '@/apps/mail/utils'

const user = inject('$user')

const show = defineModel<boolean>()

const emit = defineEmits(['reloadSignatures'])

const defaultSignature = reactive({
	user: user.data.name,
	signature_name: '',
	html_body: '',
})

const signature = useNewDoc(
	'Mail Signature',
	{ ...defaultSignature },
	{
		onSuccess: () => {
			show.value = false
			raiseToast(__('Signature created.'))
			emit('reloadSignatures')
		},
		onError: (error) => raiseToast(error.message, 'error'),
	},
)

const addSignatureOptions = computed(() => ({
	title: __('New Signature'),
	actions: [
		{
			label: __('Save'),
			variant: 'solid',
			disabled: !signature.doc.signature_name || !signature.doc.html_body,
			onClick: () => {
				signature.submit()
				show.value = false
			},
		},
	],
}))

watch(show, (val) => {
	if (val) Object.assign(signature.doc, defaultSignature)
})
</script>
