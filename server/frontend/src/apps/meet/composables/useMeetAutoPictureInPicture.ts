import { onBeforeUnmount, ref, type Ref } from 'vue'

import {
  isNativeApp,
  nativeEnableAutoPictureInPicture,
  nativeMeetEnterPictureInPicture,
} from '@/utils/native'

/**
 * Meet keeps running when the user leaves the window, without a button.
 *
 * - Installed Android app: asks the shell for Android's auto-enter PiP, so the
 *   system floats the WebView as soon as the app is backgrounded.
 * - Browser: on tab hide, request Document PiP for the meeting video. If the
 *   browser refuses (no gesture / unsupported), fall back to an in-page tile.
 */
export function useMeetAutoPictureInPicture(
  videoRef: Ref<HTMLVideoElement | null>,
  streamRef: Ref<MediaStream | null>,
  showFallback: Ref<boolean>,
) {
  const nativeAutoEnabled = ref(false)
  let listening = false

  function attachStream() {
    const video = videoRef.value
    if (video && streamRef.value && !video.srcObject) {
      video.srcObject = streamRef.value
    }
    return video
  }

  async function onVisibilityChange() {
    if (document.visibilityState !== 'hidden') {
      showFallback.value = false
      const current = document.pictureInPictureElement as HTMLVideoElement | null
      if (current && current === videoRef.value) {
        try {
          await document.exitPictureInPicture()
        } catch {
          /* the user may have closed it already */
        }
      }
      return
    }

    const video = attachStream()
    if (!video || !document.pictureInPictureEnabled) {
      showFallback.value = true
      return
    }
    try {
      await video.play()
      if (!document.pictureInPictureElement) {
        await video.requestPictureInPicture()
      }
    } catch {
      // Browsers require a user gesture for PiP; keep the call visible in-page.
      showFallback.value = true
    }
  }

  /** The manual phone control: float the meeting right now, not on tab hide. */
  async function enterNow(): Promise<boolean> {
    if (isNativeApp()) {
      const entered = await nativeMeetEnterPictureInPicture()
      if (!entered) showFallback.value = true
      return entered
    }
    const video = attachStream()
    if (!video || !document.pictureInPictureEnabled) {
      showFallback.value = true
      return false
    }
    try {
      await video.play()
      if (!document.pictureInPictureElement) await video.requestPictureInPicture()
      showFallback.value = false
      return true
    } catch {
      // A browser that needs a gesture cannot be forced into PiP from a timer;
      // the in-page tile is the same meeting, floated over the page.
      showFallback.value = true
      return false
    }
  }

  async function enable() {
    if (listening) return
    listening = true
    if (isNativeApp()) {
      nativeAutoEnabled.value = await nativeEnableAutoPictureInPicture()
      return
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
  }

  function disable() {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    showFallback.value = false
    listening = false
  }

  onBeforeUnmount(disable)

  return { nativeAutoEnabled, enable, disable, enterNow }
}
