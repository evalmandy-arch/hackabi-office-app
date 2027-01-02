/**
 * Decide whether a phone should show the lightweight read-only quick view
 * before downloading the ~10 MB WASM editor.
 */
export interface QuickViewChoice {
  hasId: boolean
  isLanding?: boolean
  width: number
  coarsePointer: boolean
  forceEdit?: boolean
}

export function shouldUseQuickView(choice: QuickViewChoice): boolean {
  if (!choice.hasId || choice.isLanding || choice.forceEdit) return false
  return choice.width < 640 || choice.coarsePointer
}

export function isEditForced(search = ''): boolean {
  return new URLSearchParams(search).has('edit')
}
