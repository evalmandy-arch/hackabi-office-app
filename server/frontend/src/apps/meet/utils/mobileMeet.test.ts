import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  hasNativeMeet: vi.fn(),
  start: vi.fn(),
  stop: vi.fn(),
  pip: vi.fn(),
  onFrame: vi.fn(),
  onError: vi.fn(),
  onStatus: vi.fn(),
}))

vi.mock('@/utils/native', () => ({
  hasNativeMeet: mocks.hasNativeMeet,
  nativeMeetStartScreenShare: mocks.start,
  nativeMeetStopScreenShare: mocks.stop,
  nativeMeetEnterPictureInPicture: mocks.pip,
  onNativeScreenFrame: mocks.onFrame,
  onNativeScreenShareError: mocks.onError,
  onNativeScreenShareStatus: mocks.onStatus,
}))

import { canScreenShare, screenShareHint } from './device'
import { startNativeScreenShare, stopNativeScreenShare } from './nativeScreenShare'

describe('Meet mobile capabilities', () => {
  const tracks = [{ stop: vi.fn() }]

  beforeEach(() => {
    vi.clearAllMocks()
    mocks.hasNativeMeet.mockReturnValue(false)
    mocks.start.mockResolvedValue(true)
    mocks.stop.mockResolvedValue(undefined)
    mocks.pip.mockResolvedValue(true)
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ close: vi.fn() }))
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ blob: async () => new Blob() }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      canvas: { width: 960, height: 540 },
      drawImage: vi.fn(),
      getImageData: vi.fn(() => ({ data: new Uint8ClampedArray([12, 34, 56, 255]) })),
    } as unknown as CanvasRenderingContext2D)
    Object.defineProperty(HTMLCanvasElement.prototype, 'captureStream', {
      configurable: true,
      value: () => ({ getTracks: () => tracks }) as unknown as MediaStream,
    })
  })

  it('shows screen share and PiP only when the native Meet plugin is present', () => {
    expect(canScreenShare()).toBe(false)
    Object.defineProperty(window, 'Capacitor', {
      configurable: true,
      value: {
        isNativePlatform: () => true,
        Plugins: { MeetNative: { startScreenShare: vi.fn() } },
      },
    })
    expect(canScreenShare()).toBe(true)
    expect(screenShareHint()).toContain("Android's permission")
    Reflect.deleteProperty(window, 'Capacitor')
  })

  it('turns native frames into a publishable MediaStream and releases capture on stop', async () => {
    mocks.hasNativeMeet.mockReturnValue(true)
    let onFrame: ((data: string) => void) | null = null
    mocks.onFrame.mockImplementation((handler) => {
      onFrame = handler
    })

    const starting = startNativeScreenShare(1000)
    window.setTimeout(() => onFrame?.('ZmFrZQ=='), 0)
    const stream = await starting
    expect(stream.getTracks()).toHaveLength(1)
    expect(mocks.start).toHaveBeenCalledTimes(1)

    stopNativeScreenShare()
    expect(mocks.stop).toHaveBeenCalledTimes(1)
    expect(tracks[0].stop).toHaveBeenCalledTimes(1)
  })

  it('refuses blank native frames instead of publishing a black screen', async () => {
    mocks.hasNativeMeet.mockReturnValue(true)
    let onFrame: ((data: string) => void) | null = null
    mocks.onFrame.mockImplementation((handler) => {
      onFrame = handler
    })
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      canvas: { width: 960, height: 540 },
      drawImage: vi.fn(),
      getImageData: vi.fn(() => ({ data: new Uint8ClampedArray([0, 0, 0, 255]) })),
    } as unknown as CanvasRenderingContext2D)

    const starting = startNativeScreenShare(1000)
    window.setTimeout(() => onFrame?.('ZmFrZQ=='), 0)

    await expect(starting).rejects.toThrow('no screen frames')
    expect(mocks.stop).toHaveBeenCalled()
  })

  it('fails fast when Android reports that capture could not start', async () => {
    mocks.hasNativeMeet.mockReturnValue(true)
    let onError: ((message: string) => void) | null = null
    mocks.onError.mockImplementation((handler) => {
      onError = handler
    })

    const starting = startNativeScreenShare(5000)
    window.setTimeout(() => onError?.('IllegalStateException: no callback'), 0)

    await expect(starting).rejects.toThrow('no callback')
    expect(mocks.stop).toHaveBeenCalled()
  })
})
