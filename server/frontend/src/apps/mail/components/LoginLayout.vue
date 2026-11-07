<template>
	<div class="min-h-screen bg-[#001F54]">
		<div class="relative z-[1] mx-auto py-8 sm:w-max sm:py-32">
			<div class="flex justify-center">
				<slot name="logo">
					<div
						class="mx-auto flex items-center justify-center rounded-lg bg-[#001F54] px-4 py-3"
					>
						<img
							:src="brandLogo"
							alt="Home Office"
							class="h-auto w-[200px] max-w-full"
							draggable="false"
						/>
					</div>
				</slot>
			</div>
			<div
				class="mx-auto w-full border-t-4 border-[#FFBF00] bg-surface-base px-4 py-8 sm:mt-6 sm:w-[26rem] sm:rounded-6 sm:px-8 sm:shadow-xl"
			>
				<div class="mb-6 text-center">
					<span
						class="text-center text-2xl leading-tight tracking-tight text-[#001F54]"
						style="font-family: 'Playfair Display', serif"
					>
						{{ title }}
					</span>
					<p class="mt-2 text-sm text-[#4A5568]">Sign in to Home Office</p>
				</div>
				<slot>
					<router-view />
				</slot>
			</div>
		</div>
		<div class="absolute bottom-4 flex w-full justify-center">
			<span class="text-xs text-white/70">Home Office</span>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import brandLogo from '@/assets/brand/logo-lockup-dark.png'

const route = useRoute()

const title = computed(() => {
	switch (route.name) {
		case 'mail-login':
			return __('Sign in to Home Office')
		case 'mail-forgot-password':
		case 'mail-reset-password':
			return __('Reset Password')
		default:
			return __('Create a new account')
	}
})
</script>
