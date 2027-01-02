import { describe, expect, it } from 'vitest'
import { isEditForced, shouldUseQuickView } from './mobileQuickView'

describe('mobile quick view gate', () => {
  it('uses quick view only for document routes on small or touch screens', () => {
    expect(shouldUseQuickView({ hasId: true, width: 390, coarsePointer: true })).toBe(true)
    expect(shouldUseQuickView({ hasId: true, width: 1200, coarsePointer: false })).toBe(false)
    expect(shouldUseQuickView({ hasId: true, isLanding: true, width: 390, coarsePointer: true })).toBe(false)
    expect(shouldUseQuickView({ hasId: false, width: 390, coarsePointer: true })).toBe(false)
    expect(shouldUseQuickView({ hasId: true, width: 390, coarsePointer: true, forceEdit: true })).toBe(false)
  })

  it('honours ?edit to bypass the preview', () => {
    expect(isEditForced('?edit=1')).toBe(true)
    expect(isEditForced('?foo=1')).toBe(false)
  })
})
