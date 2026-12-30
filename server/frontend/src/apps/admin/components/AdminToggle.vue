<template>
	<div class="flex items-start justify-between gap-3">
		<div class="min-w-0">
			<p class="text-sm text-ink-gray-8">{{ __(label) }}</p>
			<p v-if="description" class="text-ink-gray-5 text-xs">{{ __(description) }}</p>
		</div>
		<Switch v-model="open" :disabled="disabled" />
	</div>
</template>

<script setup lang="ts">
import { Switch } from 'frappe-ui'

defineProps<{
	label: string
	description?: string
	disabled?: boolean
}>()

const open = defineModel<boolean>({ default: false })
</script>
