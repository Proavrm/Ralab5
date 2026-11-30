/** Distances du référentiel de travail. Le zoom d’écran n’entre pas dans le calcul. */

export function formatWorkingDistance(graphicDistance, factor) {
  const graphic = Number(graphicDistance)
  if (!Number.isFinite(graphic)) return ''
  const meters = Number(factor) > 0 ? graphic * Number(factor) : null
  if (meters == null) return `${round(graphic)} px`
  return `${round(meters)} m`
}

export function screenConstant(viewScale, pixels) {
  const scale = Number(viewScale) > 0 ? Number(viewScale) : 1
  return pixels / scale
}

export function measureFigure(points, { cursor = null } = {}) {
  const named = (points || []).slice(-3).map((point, index) => ({
    x: Number(point.x) || 0,
    y: Number(point.y) || 0,
    id: `P${index + 1}`,
  }))
  const segments = []
  for (let index = 1; index < named.length; index += 1) {
    segments.push({
      from: named[index - 1],
      to: named[index],
      distance: index === named.length - 1,
    })
  }
  const last = segments.at(-1)
  const angle = named.length >= 3
    ? {
      vertex: named[1],
      from: named[0],
      to: named[2],
      degrees: angleDegrees(named[0], named[1], named[2]),
    }
    : null
  const preview = cursor && named.length > 0 && named.length < 3
    ? { from: named.at(-1), to: { x: Number(cursor.x) || 0, y: Number(cursor.y) || 0 } }
    : null
  if (preview) preview.distance = hypot(preview.from, preview.to)
  return {
    points: named,
    segments,
    distance: last ? hypot(last.from, last.to) : null,
    angle,
    preview,
  }
}

export function angleArc(vertex, from, to, radius) {
  const start = Math.atan2(from.y - vertex.y, from.x - vertex.x)
  const end = Math.atan2(to.y - vertex.y, to.x - vertex.x)
  let sweep = end - start
  while (sweep <= -Math.PI) sweep += 2 * Math.PI
  while (sweep > Math.PI) sweep -= 2 * Math.PI
  const r = radius
  const x1 = vertex.x + r * Math.cos(start)
  const y1 = vertex.y + r * Math.sin(start)
  const x2 = vertex.x + r * Math.cos(start + sweep)
  const y2 = vertex.y + r * Math.sin(start + sweep)
  const mid = start + sweep / 2
  return {
    d: `M ${x1} ${y1} A ${r} ${r} 0 ${Math.abs(sweep) > Math.PI ? 1 : 0} ${sweep >= 0 ? 1 : 0} ${x2} ${y2}`,
    label: {
      x: vertex.x + (r + screenConstant(1, 12) * (radius / 18 || 1)) * Math.cos(mid),
      y: vertex.y + (r + 12 * (radius / 18 || 1)) * Math.sin(mid),
    },
  }
}

function hypot(a, b) {
  return Math.hypot(b.x - a.x, b.y - a.y)
}

function angleDegrees(a, b, c) {
  const ux = a.x - b.x
  const uy = a.y - b.y
  const vx = c.x - b.x
  const vy = c.y - b.y
  return (Math.atan2(ux * vy - uy * vx, ux * vx + uy * vy) * 180) / Math.PI
}

function round(value) {
  return String(Math.round(value * 100) / 100)
}
