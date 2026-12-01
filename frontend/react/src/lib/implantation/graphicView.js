const MIN_SCALE = 0.05
const MAX_SCALE = 8

export function clampScale(scale) {
  const number = Number(scale)
  if (!Number.isFinite(number)) return 1
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, number))
}

export function nextZoom(scale, direction) {
  const factor = direction > 0 ? 1.15 : 1 / 1.15
  return clampScale(Number(scale) * factor)
}

export function zoomAtPoint({ scale, x, y, pointerX, pointerY, nextScale }) {
  const current = Number(scale) || 1
  const target = clampScale(nextScale)
  const ratio = target / current
  return {
    scale: target,
    x: pointerX - (pointerX - x) * ratio,
    y: pointerY - (pointerY - y) * ratio,
  }
}

export function fitScale({ containerWidth, containerHeight, contentWidth, contentHeight, padding = 24 }) {
  if (!containerWidth || !containerHeight || !contentWidth || !contentHeight) return 1
  const availableWidth = Math.max(1, containerWidth - padding)
  const availableHeight = Math.max(1, containerHeight - padding)
  return clampScale(Math.min(availableWidth / contentWidth, availableHeight / contentHeight))
}

export function centerTranslation({ containerWidth, containerHeight, contentWidth, contentHeight, scale }) {
  return {
    x: (containerWidth - contentWidth * scale) / 2,
    y: (containerHeight - contentHeight * scale) / 2,
  }
}

export function zoomPercent(scale) {
  return Math.round(clampScale(scale) * 100)
}

/** Le zoom d’affichage ne modifie pas les coordonnées de l’assemblage. */
export function screenDeltaToAssembly(dx, dy, viewScale) {
  const scale = Number(viewScale) || 1
  return { x: dx / scale, y: dy / scale }
}

/**
 * Le fond publié, même recadré, ne doit pas avaler l’outil d’ajout.
 * La vue et le bouton milieu laissent aussi l’événement remonter.
 * Mesure, sélection et déplacement continuent de recevoir le clic du calque.
 */
export function layerConsumesPointer(tool, button = 0) {
  if (button === 1 || tool === 'pan' || tool === 'point') return false
  return true
}

export function scaleBarLength(viewScale, { metersPerPixel = null } = {}) {
  const scale = Number(viewScale) || 1
  const worldTarget = 120 / scale
  const metric = Number(metersPerPixel) > 0
  const raw = metric ? worldTarget * metersPerPixel : worldTarget
  const length = niceLength(raw)
  const worldLength = metric ? length / metersPerPixel : length
  return {
    worldLength,
    screenPx: worldLength * scale,
    label: `${formatLength(length)} ${metric ? 'm' : 'px'}`,
    unit: metric ? 'm' : 'px',
  }
}

function niceLength(value) {
  if (!(value > 0) || !Number.isFinite(value)) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  const fraction = value / power
  const nice = fraction >= 5 ? 5 : fraction >= 2 ? 2 : 1
  return nice * power
}

function formatLength(value) {
  if (value >= 100) return String(Math.round(value))
  if (value >= 10) return String(Math.round(value * 10) / 10)
  return String(Math.round(value * 100) / 100)
}
