/**
 * Android screen share: MediaProjection frames -> canvas -> MediaStream.
 *
 * The WebView has no `getDisplayMedia`, so the native shell captures the screen
 * and sends downscaled JPEG frames. Drawing them into a canvas and calling
 * `captureStream()` gives the existing Meet/SFU path an ordinary video track —
 * no second publisher, no parallel media stack. The native permission dialog
 * and foreground-service notification are owned by MeetNativePlugin.
 */
import { nativeMeetStartScreenShare, nativeMeetStopScreenShare, onNativeScreenFrame } from '@/utils/native'

const WIDTH = 960
const HEIGHT = 540

let canvas: HTMLCanvasElement | null = null
let context: CanvasRenderingContext2D | null = null
let stream: MediaStream | null = null
let firstFrame: (() => void) | null = null
let gotFrame = false

async function paint(base64: string): Promise<void> {
  if (!canvas || !context) return
  try {
    const response = await fetch(`data:image/jpeg;base64,${base64}`)
    const blob = await response.blob()
    const bitmap = await createImageBitmap(blob)
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    bitmap.close?.()
    if (!gotFrame) {
      gotFrame = true
      firstFrame?.()
      firstFrame = null
    }
  } catch {
    // One bad frame never ends a share; the next one is ~66ms away.
  }
}

/** Start native capture and return a stream the normal screen-share code can publish. */
export async function startNativeScreenShare(timeoutMs = 15000): Promise<MediaStream> {
  if (stream) return stream
  canvas = document.createElement('canvas')
  canvas.width = WIDTH
  canvas.height = HEIGHT
  context = canvas.getContext('2d')
  if (!context || typeof canvas.captureStream !== 'function') {
    throw new Error('This browser cannot turn native frames into a stream')
  }

  gotFrame = false
  stream = canvas.captureStream(15)
  onNativeScreenFrame((frame) => void paint(frame))

  const ready = new Promise<void>((resolve) => {
    firstFrame = resolve
  })
  const started = await nativeMeetStartScreenShare()
  if (!started) {
    cleanup()
    throw new Error('Screen capture permission was not granted')
  }
  await Promise.race([
    ready,
    new Promise<void>((_, reject) =>
      window.setTimeout(() => reject(new Error('No screen frames arrived')), timeoutMs),
    ),
  ])
  return stream
}

function cleanup(): void {
  stream?.getTracks().forEach((track) => track.stop())
  stream = null
  canvas = null
  context = null
  firstFrame = null
  gotFrame = false
}

/** Always called by Meet's existing `stopScreenShare`, whatever the reason. */
export function stopNativeScreenShare(): void {
  void nativeMeetStopScreenShare()
  cleanup()
}
