import { describe, expect, it } from 'vitest'
import { createApp, h, nextTick, ref } from 'vue'

import EditorLoading from './EditorLoading.vue'

function mount(loading: boolean, label?: string) {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const flag = ref(loading)
  const app = createApp({
    setup: () => () =>
      h(EditorLoading, { loading: flag.value, ...(label ? { label } : {}) }),
  })
  app.mount(host)
  return { app, host, flag }
}

describe('EditorLoading', () => {
  it('uses Present’s centred label on an opaque surface so engine chrome is hidden', () => {
    const { app, host } = mount(true, 'Starting Writer…')
    const overlay = host.firstElementChild as HTMLElement
    expect(overlay.textContent?.trim()).toBe('Starting Writer…')
    for (const token of [
      'absolute',
      'inset-0',
      'grid',
      'place-items-center',
      'bg-surface-white',
      'text-sm',
      'text-ink-gray-6',
    ]) {
      expect(overlay.classList.contains(token)).toBe(true)
    }
    expect(overlay.classList.contains('bg-surface-white/80')).toBe(false)
    app.unmount()
  })

  it('removes the overlay once the document is on screen', async () => {
    const { app, host, flag } = mount(true)
    expect(host.children).toHaveLength(1)
    flag.value = false
    await nextTick()
    expect(host.children).toHaveLength(0)
    app.unmount()
  })

  it('falls back to the shared label', () => {
    const { app, host } = mount(true)
    expect(host.textContent?.trim()).toBe('Starting the editor…')
    app.unmount()
  })
})
