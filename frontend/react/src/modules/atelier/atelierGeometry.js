/** Similitude V18.7, identique au service atelier_geometry. */

export function worldToLocal(point, layer) {
  const angle = (-Number(layer.rotation) * Math.PI) / 180
  const scale = Number(layer.scale)
  const dx = (Number(point.x) - Number(layer.x)) / scale
  const dy = (Number(point.y) - Number(layer.y)) / scale
  return {
    x: Math.cos(angle) * dx - Math.sin(angle) * dy,
    y: Math.sin(angle) * dx + Math.cos(angle) * dy,
  }
}

export function localToWorld(point, layer) {
  const angle = (Number(layer.rotation) * Math.PI) / 180
  const scale = Number(layer.scale)
  return {
    x: Number(layer.x) + scale * (Math.cos(angle) * point.x - Math.sin(angle) * point.y),
    y: Number(layer.y) + scale * (Math.sin(angle) * point.x + Math.cos(angle) * point.y),
  }
}

export function computeCalage(pairs) {
  if (pairs.length < 2) throw new Error('Deux paires au minimum.')
  const count = pairs.length
  const ca = {
    x: pairs.reduce((sum, pair) => sum + Number(pair.a.x), 0) / count,
    y: pairs.reduce((sum, pair) => sum + Number(pair.a.y), 0) / count,
  }
  const cb = {
    x: pairs.reduce((sum, pair) => sum + Number(pair.b.x), 0) / count,
    y: pairs.reduce((sum, pair) => sum + Number(pair.b.y), 0) / count,
  }
  let horizontal = 0
  let vertical = 0
  let denominator = 0
  pairs.forEach((pair) => {
    const bx = Number(pair.b.x) - cb.x
    const by = Number(pair.b.y) - cb.y
    const ax = Number(pair.a.x) - ca.x
    const ay = Number(pair.a.y) - ca.y
    horizontal += bx * ax + by * ay
    vertical += bx * ay - by * ax
    denominator += bx * bx + by * by
  })
  if (denominator < 1e-8) throw new Error('Repères mobiles confondus.')
  const slopeA = horizontal / denominator
  const slopeB = vertical / denominator
  const x = ca.x - slopeA * cb.x + slopeB * cb.y
  const y = ca.y - slopeB * cb.x - slopeA * cb.y
  const rms = Math.sqrt(pairs.reduce((sum, pair) => {
    const dx = x + slopeA * pair.b.x - slopeB * pair.b.y - pair.a.x
    const dy = y + slopeB * pair.b.x + slopeA * pair.b.y - pair.a.y
    return sum + dx * dx + dy * dy
  }, 0) / count)
  const scale = Math.hypot(slopeA, slopeB)
  if (!Number.isFinite(rms) || scale < 1e-8) throw new Error('Repères de référence confondus ou invalides.')
  return { x, y, scale, rotation: Math.atan2(slopeB, slopeA) * 180 / Math.PI, rms }
}

export function canMove(layer, layers, fixe) {
  if (!layer || layer.ancre) return false
  if (!layer.validated) return !layer.locked
  if (!layer.composante || fixe) return false
  const group = layers.filter((item) => item.composante === layer.composante)
  return !group.some((item) => item.ancre)
}
