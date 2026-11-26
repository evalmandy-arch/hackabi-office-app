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
let blackFrames = false
let lastBitmap: ImageBitmap | null = null
let repaintTimer: number | null = null

/**
 * Android WebViews only promote a canvas' contents into a capture stream when
 * the canvas is in the document. A detached canvas yields a live track whose
 * frames are all black — the remote peer sees a black tile while the sharing
 * device reports success. Keep it in the DOM, but off-screen and inert.
 */
function attachCanvas(canvas: HTMLCanvasElement): void {
  canvas.style.position = 'fixed'
  canvas.style.left = '-9999px'
  canvas.style.top = '0'
  canvas.style.width = '1px'
  canvas.style.height = '1px'
  canvas.style.opacity = '0'
  canvas.style.pointerEvents = 'none'
  document.body.appendChild(canvas)
}

/** Detect the silent failure mode where frames arrive but contain no pixels. */
function hasVisiblePixels(ctx: CanvasRenderingContext2D): boolean {
  const points: Array<[number, number]> = [
    [0.1, 0.1], [0.5, 0.1], [0.9, 0.1],
    [0.1, 0.5], [0.5, 0.5], [0.9, 0.5],
    [0.1, 0.9], [0.5, 0.9], [0.9, 0.9],
  ]
  for (const [fx, fy] of points) {
    const x = Math.floor(ctx.canvas.width * fx)
    const y = Math.floor(ctx.canvas.height * fy)
    const pixel = ctx.getImageData(x, y, 1, 1).data
    if (pixel[0] > 8 || pixel[1] > 8 || pixel[2] > 8) return true
  }
  return false
}

async function paint(base64: string): Promise<void> {
  if (!canvas || !context) return
  try {
    const response = await fetch(`data:image/jpeg;base64,${base64}`)
    const blob = await response.blob()
    const bitmap = await createImageBitmap(blob)
    lastBitmap?.close?.()
    lastBitmap = bitmap
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    if (repaintTimer === null) {
      // captureStream() only samples a canvas when it is painted. Android sends
      // frames at ~15fps; repaint between them so the track stays live and the
      // remote peer never sees a frozen (or black) tile.
      repaintTimer = window.setInterval(() => {
        if (canvas && context && lastBitmap) {
          context.drawImage(lastBitmap, 0, 0, canvas.width, canvas.height)
        }
      }, 66)
    }
    if (!gotFrame) {
      blackFrames = !hasVisiblePixels(context)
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
  attachCanvas(canvas)
  context = canvas.getContext('2d', { alpha: false })
  if (!context || typeof canvas.captureStream !== 'function') {
    throw new Error('This browser cannot turn native frames into a stream')
  }

  gotFrame = false
  blackFrames = false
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
  if (blackFrames) {
    stopNativeScreenShare()
    throw new Error('Android sent blank screen frames. Check the screen-capture permission and try again.')
  }
  return stream
}

function cleanup(): void {
  stream?.getTracks().forEach((track) => track.stop())
  stream = null
  if (repaintTimer !== null) {
    window.clearInterval(repaintTimer)
    repaintTimer = null
  }
  lastBitmap?.close?.()
  lastBitmap = null
  canvas?.remove()
  canvas = null
  context = null
  firstFrame = null
  gotFrame = false
  blackFrames = false
}

/** Always called by Meet's existing `stopScreenShare`, whatever the reason. */
export function stopNativeScreenShare(): void {
  void nativeMeetStopScreenShare()
  cleanup()
}
