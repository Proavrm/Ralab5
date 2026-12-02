/** Projection physique du cadre. Indépendante du viewport et du navigateur. */

export const PROJECTION_CONVENTION = Object.freeze({
  axeX: 'droite',
  axeY: 'bas',
  rotationPositive: 'horaire',
  uniteFacteur: 'mm_par_unite_referentiel',
  ordre: Object.freeze(['translation_centre', 'rotation', 'facteur', 'translation_cadre']),
  pasFin: 1.01,
  pasImportant: 10,
})

export function projectToFrame(point, frame) {
  const local = translated(point, frame)
  const rotated = rotateClockwise(local.x, local.y, frame.rotation_presentation_deg)
  return {
    x: frame.largeur_mm / 2 + rotated.x * frame.facteur_projection,
    y: frame.hauteur_mm / 2 + rotated.y * frame.facteur_projection,
  }
}

export function frameToReferential(page, frame) {
  const rx = (page.x - frame.largeur_mm / 2) / frame.facteur_projection
  const ry = (page.y - frame.hauteur_mm / 2) / frame.facteur_projection
  const local = rotateClockwise(rx, ry, -frame.rotation_presentation_deg)
  return {
    x: local.x + frame.centre_referentiel.x,
    y: local.y + frame.centre_referentiel.y,
  }
}

export function moveCenter(frame, delta) {
  return {
    ...frame,
    centre_referentiel: {
      x: frame.centre_referentiel.x + delta.x,
      y: frame.centre_referentiel.y + delta.y,
    },
  }
}

export function centerOnBounds(frame, bounds) {
  return {
    ...frame,
    centre_referentiel: boundsCenter(bounds),
  }
}

export function fitBounds(frame, bounds, marginMm = 0) {
  const rotated = rotatedExtent(bounds, frame.rotation_presentation_deg)
  const availableWidth = frame.largeur_mm - marginMm * 2
  const availableHeight = frame.hauteur_mm - marginMm * 2
  if (!(availableWidth > 0) || !(availableHeight > 0) || !(rotated.width > 0) || !(rotated.height > 0)) return null
  return {
    ...frame,
    centre_referentiel: rotated.center,
    facteur_projection: Math.min(availableWidth / rotated.width, availableHeight / rotated.height),
  }
}

export function fitPoints(frame, points, marginMm = 0) {
  return fitBounds(frame, boundsOf(points), marginMm)
}

export function frameCornersInReferential(frame) {
  return [
    { x: 0, y: 0 },
    { x: frame.largeur_mm, y: 0 },
    { x: frame.largeur_mm, y: frame.hauteur_mm },
    { x: 0, y: frame.hauteur_mm },
  ].map((corner) => frameToReferential(corner, frame))
}

export function visibleReferentialBounds(frame) {
  return boundsOf(frameCornersInReferential(frame))
}

export function outsideFrame(point, frame) {
  const projected = projectToFrame(point, frame)
  return projected.x < 0 || projected.y < 0 || projected.x > frame.largeur_mm || projected.y > frame.hauteur_mm
}

export function clippedMark(point, physical, frame, text = '') {
  const origin = projectToFrame(point, frame)
  const boxes = [centeredBox(origin, physical.taille_mm, physical.taille_mm)]
  if (text) boxes.push(labelBox(origin, physical, text))
  return boxes.some((box) => boxOutside(box, frame))
}

export function factorAtStep(base, steps) {
  return base * (PROJECTION_CONVENTION.pasFin ** steps)
}

export function factorStep(base, steps, direction, coarse = false) {
  const delta = (coarse ? PROJECTION_CONVENTION.pasImportant : 1) * Math.sign(direction)
  return { steps: steps + delta, facteur: factorAtStep(base, steps + delta) }
}

export function frameWithFactor(frame, facteur) {
  return { ...frame, facteur_projection: facteur }
}

function translated(point, frame) {
  return {
    x: point.x - frame.centre_referentiel.x,
    y: point.y - frame.centre_referentiel.y,
  }
}

function rotateClockwise(x, y, degrees) {
  const radians = (degrees * Math.PI) / 180
  const cos = Math.cos(radians)
  const sin = Math.sin(radians)
  return {
    x: x * cos - y * sin,
    y: x * sin + y * cos,
  }
}

function boundsCenter(bounds) {
  return {
    x: (bounds.minX + bounds.maxX) / 2,
    y: (bounds.minY + bounds.maxY) / 2,
  }
}

function boundsOf(points) {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (const point of points) {
    minX = Math.min(minX, point.x)
    minY = Math.min(minY, point.y)
    maxX = Math.max(maxX, point.x)
    maxY = Math.max(maxY, point.y)
  }
  return { minX, minY, maxX, maxY }
}

function rotatedExtent(bounds, degrees) {
  const center = boundsCenter(bounds)
  const corners = [
    { x: bounds.minX, y: bounds.minY },
    { x: bounds.maxX, y: bounds.minY },
    { x: bounds.maxX, y: bounds.maxY },
    { x: bounds.minX, y: bounds.maxY },
  ]
  const projected = corners.map((corner) => rotateClockwise(corner.x - center.x, corner.y - center.y, degrees))
  const box = boundsOf(projected)
  return { width: box.maxX - box.minX, height: box.maxY - box.minY, center }
}

function centeredBox(origin, width, height) {
  return {
    minX: origin.x - width / 2,
    minY: origin.y - height / 2,
    maxX: origin.x + width / 2,
    maxY: origin.y + height / 2,
  }
}

function labelBox(origin, physical, text) {
  const direction = labelDirection(physical.position || 'est')
  const width = textWidthMm(text, physical.texte_pt)
  const height = (physical.texte_pt * 25.4) / 72
  const distance = physical.taille_mm / 2 + physical.decalage_mm
  const anchor = {
    x: origin.x + direction.x * distance,
    y: origin.y + direction.y * distance,
  }
  return {
    minX: Math.min(anchor.x, anchor.x + direction.x * width) - Math.abs(direction.y) * width / 2,
    maxX: Math.max(anchor.x, anchor.x + direction.x * width) + Math.abs(direction.y) * width / 2,
    minY: Math.min(anchor.y, anchor.y + direction.y * width) - Math.abs(direction.x) * height / 2,
    maxY: Math.max(anchor.y, anchor.y + direction.y * width) + Math.abs(direction.x) * height / 2,
  }
}

function labelDirection(position) {
  const diagonal = Math.SQRT1_2
  const directions = {
    est: { x: 1, y: 0 },
    ouest: { x: -1, y: 0 },
    sud: { x: 0, y: 1 },
    nord: { x: 0, y: -1 },
    'nord-est': { x: diagonal, y: -diagonal },
    'sud-est': { x: diagonal, y: diagonal },
    'sud-ouest': { x: -diagonal, y: diagonal },
    'nord-ouest': { x: -diagonal, y: -diagonal },
  }
  return directions[position] || directions.est
}

export function textWidthMm(text, fontPt, largeurEm = 0.5) {
  return String(text).length * largeurEm * fontPt * (25.4 / 72)
}

function boxOutside(box, frame) {
  return box.minX < 0 || box.minY < 0 || box.maxX > frame.largeur_mm || box.maxY > frame.hauteur_mm
}
