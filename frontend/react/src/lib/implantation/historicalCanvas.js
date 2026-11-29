function summarizeCanvas(slot, canvas) {
  const points = Array.isArray(canvas?.points) ? canvas.points : []
  const placed = points.filter((point) => point && point.x != null && point.y != null)
  return {
    slot,
    imagePath: String(canvas?.image_path || ''),
    pointCount: placed.length,
    declaredCount: points.length,
    points: placed.map((point) => ({
      code: String(point.code || point.point_code || ''),
      type: String(point.type || point.point_type || ''),
      x: point.x,
      y: point.y,
    })),
    hasCalibration: Boolean(canvas?.calibration),
    hasZone: Boolean(canvas?.zone_rect),
    technicalSlot: slot,
  }
}

const STORED_TYPE_LABELS = {
  SONDAGE_CAROTTE: 'Sondage carotté',
  SONDAGE_PELLE: 'Sondage à la pelle',
  DENSITE_ENROBES: 'Densité enrobés',
  REPERE: 'Repère',
  OBSERVATION: 'Observation',
}

export function displayStoredPointType(type) {
  const text = String(type || '').trim()
  if (!text) return ''
  const key = text.toUpperCase().replace(/\s+/g, '_')
  return STORED_TYPE_LABELS[key] || text
}

export function formatReadingNumber(value) {
  const number = typeof value === 'number' ? value : Number(String(value).replace(',', '.'))
  if (!Number.isFinite(number)) return '—'
  return new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 }).format(number)
}

export function historicalEntryTitle(entry) {
  const slot = String(entry?.technicalSlot || entry?.slot || '')
  if (slot === 'canvas') return 'Points du plan'
  if (slot.startsWith('canvas_by_feuille:')) return 'Points associés à une feuille'
  return 'Points enregistrés'
}

/** Lecture seule de l’ancien canevas. N’attribue aucune fiabilité. */
export function readHistoricalCanvases(plan) {
  const payload = plan?.payload && typeof plan.payload === 'object' ? plan.payload : {}
  const entries = []
  if (payload.canvas && typeof payload.canvas === 'object') {
    entries.push(summarizeCanvas('canvas', payload.canvas))
  }
  const byFeuille = payload.canvas_by_feuille
  if (byFeuille && typeof byFeuille === 'object') {
    for (const [key, value] of Object.entries(byFeuille)) {
      if (value && typeof value === 'object') {
        entries.push(summarizeCanvas(`canvas_by_feuille:${key}`, value))
      }
    }
  }
  return {
    provenance: 'ancien_canevas',
    provenanceLabel: 'Ancien canevas',
    reliability: null,
    entries,
  }
}
