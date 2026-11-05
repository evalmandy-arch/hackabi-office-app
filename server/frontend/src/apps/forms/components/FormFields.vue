<template>
  <!-- One form's questions. Used by the in-app fill screen and the public page,
       so a form looks and behaves the same wherever it is opened. -->
  <div class="space-y-5">
    <div v-for="field in fields" :key="field.key">
      <h3
        v-if="field.type === 'heading'"
        class="border-b border-outline-gray-1 pb-1 text-lg-semibold text-ink-gray-9"
      >
        {{ field.label }}
      </h3>

      <p v-else-if="field.type === 'paragraph'" class="text-p-sm text-ink-gray-6">
        {{ field.label }}
      </p>

      <figure v-else-if="field.type === 'image'" class="m-0">
        <img
          v-if="field.image"
          :src="field.image"
          :alt="field.label"
          class="max-h-72 w-full rounded-4 border border-outline-gray-1 object-cover"
        />
        <figcaption v-if="field.caption" class="mt-1 text-p-sm text-ink-gray-5">
          {{ field.caption }}
        </figcaption>
      </figure>

      <template v-else>
        <label
          class="block text-p-sm font-medium text-ink-gray-8"
          :for="'f-' + field.key"
        >
          {{ field.label }}
          <span v-if="field.required" :style="{ color: themeColor }">*</span>
        </label>
        <p v-if="field.help" class="text-p-sm text-ink-gray-5">{{ field.help }}</p>

        <!-- Multiple choice -->
        <div v-if="field.type === 'radio'" class="mt-2 space-y-2">
          <label
            v-for="option in field.options || []"
            :key="option"
            class="flex items-center gap-2 text-p-base text-ink-gray-8"
          >
            <input
              v-model="values[field.key]"
              type="radio"
              :name="'r-' + field.key"
              :value="option"
              :style="{ accentColor: themeColor }"
              class="size-4"
            />
            {{ option }}
          </label>
        </div>

        <!-- Checkboxes -->
        <div v-else-if="field.type === 'checkboxes'" class="mt-2 space-y-2">
          <label
            v-for="option in field.options || []"
            :key="option"
            class="flex items-center gap-2 text-p-base text-ink-gray-8"
          >
            <input
              v-model="values[field.key]"
              type="checkbox"
              :value="option"
              :style="{ accentColor: themeColor }"
              class="size-4"
            />
            {{ option }}
          </label>
        </div>

        <!-- Linear scale -->
        <div v-else-if="field.type === 'scale'" class="mt-2">
          <div class="flex items-center gap-1">
            <button
              v-for="step in scaleSteps(field)"
              :key="step"
              type="button"
              class="flex size-9 items-center justify-center rounded-3 border text-p-sm"
              :class="
                String(values[field.key]) === String(step)
                  ? 'border-transparent text-white'
                  : 'border-outline-gray-2 text-ink-gray-7'
              "
              :style="
                String(values[field.key]) === String(step)
                  ? { backgroundColor: themeColor }
                  : {}
              "
              @click="values[field.key] = String(step)"
            >
              {{ step }}
            </button>
          </div>
          <div
            v-if="field.min_label || field.max_label"
            class="mt-1 flex justify-between text-p-sm text-ink-gray-5"
          >
            <span>{{ field.min_label }}</span>
            <span>{{ field.max_label }}</span>
          </div>
        </div>

        <!-- Dropdown -->
        <select
          v-else-if="field.type === 'select'"
          :id="'f-' + field.key"
          v-model="values[field.key]"
          class="mt-1 w-full rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9"
        >
          <option value="">Choose…</option>
          <option v-for="option in field.options || []" :key="option" :value="option">
            {{ option }}
          </option>
        </select>

        <!-- Long answer -->
        <textarea
          v-else-if="field.type === 'textarea'"
          :id="'f-' + field.key"
          v-model="values[field.key]"
          rows="4"
          class="mt-1 w-full resize-none rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9"
        ></textarea>

        <!-- Single checkbox -->
        <label
          v-else-if="field.type === 'checkbox'"
          class="mt-2 flex items-center gap-2 text-p-base text-ink-gray-8"
        >
          <input
            :id="'f-' + field.key"
            v-model="values[field.key]"
            type="checkbox"
            :style="{ accentColor: themeColor }"
            class="size-5"
          />
          Yes
        </label>

        <!-- Signature -->
        <div v-else-if="field.type === 'signature'" class="mt-1">
          <input
            :id="'f-' + field.key"
            v-model="values[field.key]"
            type="text"
            placeholder="Type your full name to sign"
            class="w-full rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-3 text-p-base italic text-ink-gray-9"
          />
          <p class="mt-1 text-p-sm text-ink-gray-5">
            Typing your name is your signature on this form.
          </p>
        </div>

        <!-- File or picture upload -->
        <div v-else-if="field.type === 'file'" class="mt-1">
          <input
            :id="'f-' + field.key"
            type="file"
            :accept="field.accept || undefined"
            class="block w-full text-p-sm text-ink-gray-7"
            @change="pickFile(field, $event)"
          />
          <div v-if="attachments[field.key]" class="mt-2">
            <img
              v-if="isPicture(attachments[field.key])"
              :src="previewOf(attachments[field.key])"
              class="max-h-40 rounded-3 border border-outline-gray-1"
              alt=""
            />
            <p class="mt-1 truncate text-p-sm text-ink-amber-7">
              {{ attachments[field.key].name }} — will upload when you send.
            </p>
            <button
              type="button"
              class="text-p-sm text-ink-gray-5 underline"
              @click="clearFile(field)"
            >
              Remove
            </button>
          </div>
          <p v-else-if="values[field.key]" class="mt-1 truncate text-p-sm text-ink-gray-5">
            {{ values[field.key] }}
          </p>
        </div>

        <!-- Everything else is a text-like input -->
        <input
          v-else
          :id="'f-' + field.key"
          v-model="values[field.key]"
          :type="inputType(field.type)"
          :inputmode="field.type === 'number' ? 'decimal' : undefined"
          class="mt-1 w-full rounded-3 border border-outline-gray-2 bg-surface-base px-3 py-2 text-p-base text-ink-gray-9"
        />
      </template>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount } from 'vue'

const props = defineProps({
  fields: { type: Array, default: () => [] },
  values: { type: Object, required: true },
  attachments: { type: Object, required: true },
  themeColor: { type: String, default: '#2563eb' },
})

const emit = defineEmits(['pick-file', 'clear-file'])

const previews = new Map()

function inputType(type) {
  if (type === 'number') return 'number'
  if (type === 'date') return 'date'
  if (type === 'time') return 'time'
  if (type === 'email') return 'email'
  if (type === 'phone') return 'tel'
  return 'text'
}

function scaleSteps(field) {
  const low = Number(field.min || 1)
  const high = Number(field.max || 5)
  const steps = []
  for (let step = low; step <= high; step += 1) steps.push(step)
  return steps
}

function pickFile(field, event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  emit('pick-file', field, file)
}

function clearFile(field) {
  emit('clear-file', field)
}

function isPicture(item) {
  return String(item?.mime || '').startsWith('image/')
}

function previewOf(item) {
  if (!item?.blob) return ''
  if (!previews.has(item)) {
    previews.set(item, URL.createObjectURL(item.blob))
  }
  return previews.get(item)
}

onBeforeUnmount(() => {
  for (const url of previews.values()) URL.revokeObjectURL(url)
  previews.clear()
})
</script>
