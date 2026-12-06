export const WIDTH_KEY = 'ralab5.document.viewer.width'

export function initialPaneWidth(stored, viewportWidth = 1280) {
  const view = Number(viewportWidth) > 0 ? Number(viewportWidth) : 1280
  const balanced = Math.max(360, Math.round(view * 0.5))
  const min = Math.round(view * 0.4)
  const max = Math.round(view * 0.56)
  const saved = Number(stored)
  if (!Number.isFinite(saved) || saved < min || saved > max) return balanced
  return saved
}

export function zoomAround(metrics, nextScale) {
  const scale = Number(metrics.scale) > 0 ? Number(metrics.scale) : 1
  const ratio = nextScale / scale
  return {
    scale: nextScale,
    left: (Number(metrics.scrollLeft) + Number(metrics.clientWidth) / 2) * ratio - Number(metrics.clientWidth) / 2,
    top: (Number(metrics.scrollTop) + Number(metrics.clientHeight) / 2) * ratio - Number(metrics.clientHeight) / 2,
  }
}

export function fitScale(mode, page, box) {
  const width = Number(page?.width) || 1
  const height = Number(page?.height) || 1
  const boxWidth = Math.max(1, Number(box?.width) || 1)
  const boxHeight = Math.max(1, Number(box?.height) || 1)
  if (mode === 'page') return Math.min(boxWidth / width, boxHeight / height)
  return boxWidth / width
}

export function pageNumber(value) {
  const match = String(value ?? '').match(/\d+/)
  const page = match ? Number(match[0]) : 0
  return page > 0 ? page : 0
}

function finiteRectangle(values) {
  if (!Array.isArray(values) || values.length !== 4) return null
  const numbers = values.map(Number)
  if (!numbers.every((item) => Number.isFinite(item))) return null
  return numbers
}

export function rectangleZone(original) {
  const candidates = [original?.zone, original?.rectangle, original?.bbox, original?.emprise]
  for (const candidate of candidates) {
    const rectangle = finiteRectangle(candidate)
    if (rectangle) return rectangle
    if (candidate && ['x', 'y', 'largeur', 'hauteur'].every((key) => Number.isFinite(Number(candidate[key])))) {
      const x = Number(candidate.x)
      const y = Number(candidate.y)
      return [x, y, x + Number(candidate.largeur), y + Number(candidate.hauteur)]
    }
  }
  return null
}

export function sourceTarget(item) {
  const original = item?.original || item || {}
  const page = pageNumber(original.page)
  if (!page) return null
  return { page, zone: rectangleZone(original) }
}
