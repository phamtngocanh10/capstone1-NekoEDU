// Keep pointer, touch and keyboard interactions consistent. A click pins a
// month until the user selects it again, presses Escape or clicks elsewhere.
export function financialMonthSelection(current, { type, index, anchor }) {
  const sameMonth = current != null && current.index === index
  switch (type) {
    case 'hover':
      return sameMonth && current.mode === 'pinned' ? current : { index, anchor, mode: 'hover' }
    case 'leave':
      return sameMonth && current.mode === 'hover' ? null : current
    case 'focus':
      return sameMonth && current.mode === 'pinned' ? current : { index, anchor, mode: 'focus' }
    case 'blur':
      return sameMonth && current.mode === 'focus' ? null : current
    case 'toggle':
      return sameMonth && current.mode === 'pinned' ? null : { index, anchor, mode: 'pinned' }
    case 'dismiss':
      return null
    default:
      return current
  }
}

// All measurements are viewport coordinates because the tooltip uses a fixed
// portal. Clamp its actual size, including translated labels, at both edges.
export function placeFinancialTooltip(anchor, tooltip, viewport) {
  const padding = 12, gap = 10
  const maxLeft = Math.max(padding, viewport.width - tooltip.width - padding)
  const maxTop = Math.max(padding, viewport.height - tooltip.height - padding)
  const clamp = (value, low, high) => Math.min(Math.max(value, low), high)
  let left = anchor.left + (anchor.right - anchor.left - tooltip.width) / 2
  let top = anchor.top - tooltip.height - gap
  if (top < padding) {
    // With no room above, prefer a side placement, then below on narrow screens.
    if (anchor.right + gap + tooltip.width <= viewport.width - padding) {
      left = anchor.right + gap
      top = anchor.top + (anchor.bottom - anchor.top - tooltip.height) / 2
    } else if (anchor.left - gap - tooltip.width >= padding) {
      left = anchor.left - tooltip.width - gap
      top = anchor.top + (anchor.bottom - anchor.top - tooltip.height) / 2
    } else {
      top = anchor.bottom + gap
    }
  }
  return {
    left: clamp(left, padding, maxLeft),
    top: clamp(top, padding, maxTop),
    visible: anchor.right > 0 && anchor.left < viewport.width && anchor.bottom > 0 && anchor.top < viewport.height,
  }
}
