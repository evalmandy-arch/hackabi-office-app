<template>
  <!-- One form's questions. Used by the in-app fill screen and the public page,
       so a form looks and behaves the same wherever it is opened.
       All controls are Frappe UI (FormControl / Checkbox / RadioGroup) so
       spacing, focus rings and typography match the rest of the suite. -->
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
          v-if="field.type !== 'radio' && field.type !== 'checkboxes' && field.type !== 'checkbox'"
          class="block text-p-sm font-medium text-ink-gray-8"
          :for="'f-' + field.key"
        >
          {{ field.label }}
          <span v-if="field.required" :style="{ color: themeColor }">*</span>
        </label>
        <p v-if="field.help && field.type !== 'radio' && field.type !== 'checkboxes' && field.type !== 'checkbox'" class="mt-0.5 text-p-sm text-ink-gray-5">
          {{ field.help }}
        </p>

        <!-- Multiple choice -->
        <RadioGroup
          v-if="field.type === 'radio'"
          v-model="values[field.key]"
          :label="field.label"
          :description="field.help"
          :required="!!field.required"
          class="mt-1"
        >
          <Radio
            v-for="option in field.options || []"
            :key="option"
            :value="option"
            :label="option"
          />
        </RadioGroup>

        <!-- Checkboxes (multi) -->
        <div v-else-if="field.type === 'checkboxes'" class="mt-2">
          <p class="text-p-sm font-medium text-ink-gray-8">
            {{ field.label }}<span v-if="field.required" :style="{ color: themeColor }">*</span>
          </p>
          <p v-if="field.help" class="mt-0.5 text-p-sm text-ink-gray-5">{{ field.help }}</p>
          <div class="mt-2 space-y-2">
            <Checkbox
              v-for="option in field.options || []"
              :key="option"
              :model-value="(values[field.key] || []).includes(option)"
              :label="option"
              variant="outline"
              @update:model-value="(checked) => toggleCheck(field.key, option, checked)"
            />
          </div>
        </div>

        <!-- Linear scale -->
        <div v-else-if="field.type === 'scale'" class="mt-2">
          <div class="flex flex-wrap items-center gap-1.5">
            <Button
              v-for="step in scaleSteps(field)"
              :key="step"
              :variant="String(values[field.key]) === String(step) ? 'solid' : 'subtle'"
              :theme="String(values[field.key]) === String(step) ? 'blue' : 'gray'"
              :label="String(step)"
              :style="String(values[field.key]) === String(step) ? { backgroundColor: themeColor, borderColor: themeColor, color: '#fff' } : {}"
              @click="values[field.key] = String(step)"
            />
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
        <FormControl
          v-else-if="field.type === 'select'"
          :id="'f-' + field.key"
          v-model="values[field.key]"
          type="select"
          variant="outline"
          size="md"
          placeholder="Choose…"
          class="mt-1"
          :options="field.options || []"
        />

        <!-- Long answer -->
        <FormControl
          v-else-if="field.type === 'textarea'"
          :id="'f-' + field.key"
          v-model="values[field.key]"
          type="textarea"
          variant="outline"
          size="md"
          :rows="4"
          class="mt-1"
        />

        <!-- Single checkbox -->
        <Checkbox
          v-else-if="field.type === 'checkbox'"
          :id="'f-' + field.key"
          v-model="values[field.key]"
          :label="field.label + (field.required ? ' *' : '')"
          :description="field.help"
          class="mt-2"
        />

        <!-- Signature -->
        <div v-else-if="field.type === 'signature'" class="mt-1">
          <FormControl
            :id="'f-' + field.key"
            v-model="values[field.key]"
            type="text"
            variant="outline"
            size="md"
            placeholder="Type your full name to sign"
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
            <Button
              variant="ghost"
              size="sm"
              label="Remove"
              @click="clearFile(field)"
            />
          </div>
          <p v-else-if="values[field.key]" class="mt-1 truncate text-p-sm text-ink-gray-5">
            {{ values[field.key] }}
          </p>
        </div>

        <!-- Everything else is a text-like input -->
        <FormControl
          v-else
          :id="'f-' + field.key"
          v-model="values[field.key]"
          :type="inputType(field.type)"
          variant="outline"
          size="md"
          class="mt-1"
        />
      </template>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount } from 'vue'
import { Button, Checkbox, FormControl, Radio, RadioGroup } from 'frappe-ui'

const props = defineProps({
  fields: { type: Array, default: () => [] },
  values: { type: Object, required: true },
  attachments: { type: Object, required: true },
  themeColor: { type: String, default: '#001F54' },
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

function toggleCheck(key, option, checked) {
  const current = Array.isArray(props.values[key]) ? [...props.values[key]] : []
  const next = checked
    ? (current.includes(option) ? current : [...current, option])
    : current.filter((item) => item !== option)
  props.values[key] = next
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
