/**
 * Android screen share: MediaProjection frames -> canvas -> MediaStream.
 *
 * The WebView has no `getDisplayMedia`, so the native shell captures the screen
 * and sends downscaled JPEG frames. Drawing them into a canvas and calling
 * `captureStream()` gives the existing Meet/SFU path an ordinary video track —
 * no second publisher, no parallel media stack. The native permission dialog
 * and foreground-service notification are owned by MeetNativePlugin.
 */
import {
  nativeMeetStartScreenShare,
  nativeMeetStopScreenShare,
  onNativeScreenFrame,
  onNativeScreenShareError,
  onNativeScreenShareStatus,
} from '@/utils/native'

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

// A second consumer of the published stream, purely for diagnostics: Android
// WebView can accept a canvas stream and encode black, which looks identical
// to a capture failure from the remote side. Reading the stream back separates
// "we never painted" from "the compositor dropped it on the way out".
let probeVideo: HTMLVideoElement | null = null
let probeCanvas: HTMLCanvasElement | null = null
let probeContext: CanvasRenderingContext2D | null = null
let probeTimer: number | null = null
let probeCallback: number | null = null

/**
 * One in-flight start per page. A second tap used to get the half-built stream
 * back immediately and publish the grey pre-fill before any real frame
 * existed, which looked exactly like a black screen on the other side.
 */
let starting: Promise<MediaStream> | null = null
let failPending: ((error: Error) => void) | null = null
let detachErrorListener: (() => void) | null = null
let detachStatusListener: (() => void) | null = null

function bindNativeErrorListener(): void {
  detachErrorListener?.()
  detachStatusListener?.()
  detachErrorListener = onNativeScreenShareError((message) => {
    debug.lastError = message
    failPending?.(new Error(message))
  })
  detachStatusListener = onNativeScreenShareStatus((stage) => {
    debug.nativeStage = stage
  })
}

export interface ScreenShareDebug {
  frames: number
  painted: number
  seenPixels: boolean
  pushFrames: boolean
  canvasAttached: boolean
  trackState: string
  lastPaintAt: number
  lastError: string
  /** Last stage Android reported before going silent (permission/service/display/frame). */
  nativeStage: string
  /** Brightest pixel read back from the stream we actually publish (-1 = no frame yet). */
  outPixels: number
  outWidth: number
  outHeight: number
  outFrames: number
  outError: string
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
  nativeStage: '',
  outPixels: -1,
  outWidth: 0,
  outHeight: 0,
  outFrames: 0,
  outError: '',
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
    // Android captures at the device's own aspect ratio: a portrait phone is
    // tall, not 16:9. Match the canvas to the frame instead of stretching it
    // into the 960x540 placeholder that existed before the first JPEG arrived.
    if (bitmap.width > 0 && bitmap.height > 0) {
      if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
        canvas.width = bitmap.width
        canvas.height = bitmap.height
      }
    }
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

/**
 * Read the published stream back into a tiny probe canvas. `outPixels` is the
 * brightest sample of the last decoded frame: 0 means the track really is
 * black, >0 means the stream is fine and the black tile is downstream.
 */
function attachStreamProbe(target: MediaStream): void {
  try {
    const video = document.createElement('video')
    video.muted = true
    video.playsInline = true
    video.autoplay = true
    video.style.position = 'fixed'
    video.style.left = '0'
    video.style.top = '0'
    video.style.width = '2px'
    video.style.height = '2px'
    video.style.opacity = '0.01'
    video.style.pointerEvents = 'none'
    video.srcObject = target
    document.body.appendChild(video)
    probeVideo = video

    probeCanvas = document.createElement('canvas')
    probeCanvas.width = 16
    probeCanvas.height = 9
    probeContext = probeCanvas.getContext('2d', { willReadFrequently: true })
    void video.play().catch(() => {})

    const countFrame = () => {
      debug.outFrames += 1
      const tracked = probeVideo as
        | (HTMLVideoElement & { requestVideoFrameCallback?: (cb: () => void) => number })
        | null
      if (tracked?.requestVideoFrameCallback) {
        probeCallback = tracked.requestVideoFrameCallback(countFrame)
      }
    }
    const tracked = video as HTMLVideoElement & {
      requestVideoFrameCallback?: (cb: () => void) => number
    }
    if (tracked.requestVideoFrameCallback) {
      probeCallback = tracked.requestVideoFrameCallback(countFrame)
    }

    const sample = () => {
      probeTimer = null
      if (!probeVideo || !probeContext) return
      if (probeVideo.videoWidth && probeVideo.videoHeight) {
        try {
          probeContext.drawImage(probeVideo, 0, 0, 16, 9)
          const data = probeContext.getImageData(0, 0, 16, 9).data
          let max = 0
          for (let i = 0; i < data.length; i += 4) {
            max = Math.max(max, data[i], data[i + 1], data[i + 2])
          }
          debug.outPixels = max
          debug.outWidth = probeVideo.videoWidth
          debug.outHeight = probeVideo.videoHeight
        } catch (error) {
          debug.outError = error instanceof Error ? error.message : String(error)
        }
      }
      probeTimer = window.setTimeout(sample, 500)
    }
    sample()
  } catch {
    /* diagnostics only: never let the probe break a share */
  }
}

function stopStreamProbe(): void {
  if (probeTimer !== null) {
    window.clearTimeout(probeTimer)
    probeTimer = null
  }
  if (probeCallback !== null && probeVideo) {
    const tracked = probeVideo as HTMLVideoElement & {
      cancelVideoFrameCallback?: (id: number) => void
    }
    tracked.cancelVideoFrameCallback?.(probeCallback)
    probeCallback = null
  }
  if (probeVideo) {
    probeVideo.srcObject = null
    probeVideo.remove()
    probeVideo = null
  }
  probeCanvas = null
  probeContext = null
}

/** Start native capture and return a stream the normal screen-share code can publish. */
export function startNativeScreenShare(timeoutMs = 15000): Promise<MediaStream> {
  if (starting) return starting
  if (stream) return Promise.resolve(stream)
  starting = startNativeScreenShareNow(timeoutMs).finally(() => {
    starting = null
  })
  return starting
}

async function startNativeScreenShareNow(timeoutMs: number): Promise<MediaStream> {
  bindNativeErrorListener()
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
    nativeStage: '',
    outPixels: -1,
    outWidth: 0,
    outHeight: 0,
    outFrames: 0,
    outError: '',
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
  attachStreamProbe(stream)
  onNativeScreenFrame((frame) => void paint(frame))

  const ready = new Promise<void>((resolve, reject) => {
    readyWithPixels = resolve
    failPending = reject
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
            : `Android produced no screen frames (stage: ${debug.nativeStage || 'none'}). Check the screen-capture permission and try again.`,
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
  detachErrorListener?.()
  detachErrorListener = null
  detachStatusListener?.()
  detachStatusListener = null
  stopStreamProbe()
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
  // Leaving the meeting while capture is still starting must not leave the
  // caller waiting for the timeout.
  failPending?.(new Error('Screen share was stopped'))
  failPending = null
  seenPixels = false
  lastPaintAt = 0
  debug.nativeStage = ''
  debug.canvasAttached = false
  debug.trackState = ''
}

/** Always called by Meet's existing `stopScreenShare`, whatever the reason. */
export function stopNativeScreenShare(): void {
  void nativeMeetStopScreenShare()
  cleanup()
}
