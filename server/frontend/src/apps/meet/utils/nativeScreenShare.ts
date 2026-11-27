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
let readyWithPixels: (() => void) | null = null
let seenPixels = false
let lastBitmap: ImageBitmap | null = null
let repaintFrame: number | null = null
let lastPaintAt = 0
/** A canvas track that supports `requestFrame()` gives us explicit frame pushes. */
let canvasTrack: (MediaStreamTrack & { requestFrame?: () => void }) | null = null

export interface ScreenShareDebug {
  frames: number
  painted: number
  seenPixels: boolean
  pushFrames: boolean
  canvasAttached: boolean
  trackState: string
  lastPaintAt: number
  lastError: string
}

let debug: ScreenShareDebug = {
  frames: 0,
  painted: 0,
  seenPixels: false,
  pushFrames: false,
  canvasAttached: false,
  trackState: '',
  lastPaintAt: 0,
  lastError: '',
}

/** Small, sanitized snapshot for the `?meetDebug=1` overlay. Never logs pixels. */
export function screenShareDebug(): ScreenShareDebug {
  return { ...debug, trackState: canvasTrack?.readyState || '' }
}

/**
 * Android WebViews only promote a canvas' contents into a capture stream when
 * the canvas is in the document. A detached canvas yields a live track whose
 * frames are all black — the remote peer sees a black tile while the sharing
 * device reports success. Keep it in the DOM, but off-screen and inert.
 */
function attachCanvas(canvas: HTMLCanvasElement): void {
  // Keep it inside the viewport: a canvas parked at -9999px is culled by some
  // WebViews, and captureStream() then emits black even though frames arrive.
  canvas.style.position = 'fixed'
  canvas.style.left = '0'
  canvas.style.top = '0'
  canvas.style.width = '2px'
  canvas.style.height = '2px'
  canvas.style.opacity = '0.01'
  canvas.style.zIndex = '-1'
  canvas.style.pointerEvents = 'none'
  document.body.appendChild(canvas)
  // Force a layout so the compositor has a box to sample before frames start.
  canvas.getBoundingClientRect()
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
  debug.frames += 1
  if (!canvas || !context) return
  try {
    const response = await fetch(`data:image/jpeg;base64,${base64}`)
    const blob = await response.blob()
    const bitmap = await createImageBitmap(blob)
    lastBitmap?.close?.()
    lastBitmap = bitmap
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    canvasTrack?.requestFrame?.()
    lastPaintAt = Date.now()
    if (repaintFrame === null) {
      // captureStream() only samples a canvas when it is painted. Some WebViews
      // ignore setInterval painting entirely, so repaint on animation frames.
      const repaint = () => {
        repaintFrame = null
        if (canvas && context && lastBitmap && Date.now() - lastPaintAt >= 50) {
          context.drawImage(lastBitmap, 0, 0, canvas.width, canvas.height)
          canvasTrack?.requestFrame?.()
          lastPaintAt = Date.now()
        }
        repaintFrame = window.requestAnimationFrame(repaint)
      }
      repaintFrame = window.requestAnimationFrame(repaint)
    }
    // Do not publish on the first frame: the first JPEG can be black while the
    // permission sheet closes. Wait for real pixels so remote peers never get
    // a black tile that looks like a successful share.
    debug.painted += 1
    debug.lastPaintAt = Date.now()
    if (!seenPixels && hasVisiblePixels(context)) {
      seenPixels = true
      debug.seenPixels = true
      readyWithPixels?.()
      readyWithPixels = null
    }
  } catch (error) {
    // One bad frame never ends a share; the next one is ~66ms away.
    debug.lastError = error instanceof Error ? error.message : String(error)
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

  seenPixels = false
  debug = {
    frames: 0,
    painted: 0,
    seenPixels: false,
    pushFrames: false,
    canvasAttached: true,
    trackState: '',
    lastPaintAt: 0,
    lastError: '',
  }
  // Paint once before captureStream: a WebView that has never composited the
  // canvas gives every captured frame a black body, whatever we draw later.
  if (typeof context.fillRect === 'function') {
    context.fillStyle = '#333333'
    context.fillRect(0, 0, canvas.width, canvas.height)
  }
  // Frame-rate 0 + requestFrame() is the reliable path where it exists — the
  // track is pushed exactly when a native frame lands instead of sampled.
  const probe = canvas.captureStream(0)
  const probeTrack = (probe.getVideoTracks ? probe.getVideoTracks() : probe.getTracks())[0] as
    | (MediaStreamTrack & { requestFrame?: () => void })
    | undefined
  const pushFrames = typeof probeTrack?.requestFrame === 'function'
  stream = pushFrames ? probe : canvas.captureStream(15)
  canvasTrack = (pushFrames ? probeTrack : (stream.getVideoTracks ? stream.getVideoTracks() : stream.getTracks())[0]) as
    | (MediaStreamTrack & { requestFrame?: () => void })
    | null
  // Give the track one painted frame before native JPEGs arrive: some WebViews
  // otherwise keep the first (black) frame cached in the encoder.
  debug.pushFrames = pushFrames
  canvasTrack?.requestFrame?.()
  onNativeScreenFrame((frame) => void paint(frame))

  const ready = new Promise<void>((resolve) => {
    readyWithPixels = resolve
  })
  const started = await nativeMeetStartScreenShare()
  if (!started) {
    cleanup()
    throw new Error('Screen capture permission was not granted')
  }
  try {
    await Promise.race([
      ready,
      new Promise<void>((_, reject) =>
        window.setTimeout(() => reject(new Error(
          seenPixels
            ? 'No screen frames arrived'
            : 'Android sent blank screen frames. Check the screen-capture permission and try again.',
        )), timeoutMs),
      ),
    ])
  } catch (error) {
    stopNativeScreenShare()
    throw error
  }
  return stream
}

function cleanup(): void {
  stream?.getTracks().forEach((track) => track.stop())
  stream = null
  canvasTrack = null
  if (repaintFrame !== null) {
    window.cancelAnimationFrame(repaintFrame)
    repaintFrame = null
  }
  lastBitmap?.close?.()
  lastBitmap = null
  canvas?.remove()
  canvas = null
  context = null
  readyWithPixels = null
  seenPixels = false
  lastPaintAt = 0
  debug.canvasAttached = false
  debug.trackState = ''
}

/** Always called by Meet's existing `stopScreenShare`, whatever the reason. */
export function stopNativeScreenShare(): void {
  void nativeMeetStopScreenShare()
  cleanup()
}
