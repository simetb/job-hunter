// Pure geometry of the guided tour popover.
const MARGIN = 12
const GAP = 14

export interface Box {
  top: number
  left: number
  width: number
  height: number
}

/** Places a popover of the given size beside the target, inside the viewport. */
export function placePopover(target: Box | null, size: { width: number; height: number }, viewport: { width: number; height: number }) {
  const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(value, max))
  const maxLeft = viewport.width - size.width - MARGIN
  const maxTop = viewport.height - size.height - MARGIN
  if (!target) {
    return { top: clamp((viewport.height - size.height) / 2, MARGIN, maxTop), left: clamp((viewport.width - size.width) / 2, MARGIN, maxLeft) }
  }
  const centeredLeft = clamp(target.left + target.width / 2 - size.width / 2, MARGIN, maxLeft)
  const centeredTop = clamp(target.top + target.height / 2 - size.height / 2, MARGIN, maxTop)
  const below = target.top + target.height + GAP
  const above = target.top - size.height - GAP
  const right = target.left + target.width + GAP
  const left = target.left - size.width - GAP
  if (right + size.width <= viewport.width - MARGIN) return { top: centeredTop, left: right }
  if (below + size.height <= viewport.height - MARGIN) return { top: below, left: centeredLeft }
  if (above >= MARGIN) return { top: above, left: centeredLeft }
  if (left >= MARGIN) return { top: centeredTop, left }
  // No side fits (tall target on a small screen): overlay the lower part of the viewport.
  return { top: maxTop, left: centeredLeft }
}

