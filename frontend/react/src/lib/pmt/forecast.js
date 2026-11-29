/** Lignes prévisionnelles PMT. Une ligne vide n'est pas une mesure réalisée. */

export const MAX_PLANNED_PMT_POINTS = 200

function filled(value) {
  if (value == null) return false
  if (Array.isArray(value)) return value.some(filled)
  if (typeof value === 'object') return Object.values(value).some(filled)
  return String(value).trim() !== ''
}

export function pmtRowIsMeasured(row) {
  if (!row || typeof row !== 'object') return false
  return ['profondeur_macrotexture_mm', 'pmt_mm', 'diametre_moyen_tache_mm'].some((key) => {
    const value = row[key]
    if (value == null || value === '') return false
    const parsed = Number(String(value).replace(/\s/g, '').replace(',', '.'))
    return Number.isFinite(parsed)
  })
}

export function pmtRowHasUsefulContent(row) {
  if (!row || typeof row !== 'object') return false
  if (pmtRowIsMeasured(row)) return true
  if (Array.isArray(row.position_codes) && row.position_codes.length > 0) return true
  if (Array.isArray(row.diametres_mm) && row.diametres_mm.some((value) => String(value ?? '').trim() !== '')) return true
  const scalars = [
    'diametre_moyen_saisi_mm', 'diametre_moyen_calcule_mm', 'pmt_saisie_mm',
    'volume_specifique_mm3', 'volume_utilise_mm3', 'observation', 'observations', 'profil',
  ]
  if (scalars.some((key) => String(row[key] ?? '').trim() !== '')) return true
  const links = ['point_terrain_id', 'implantation_id', 'plan_point_id']
  if (links.some((key) => filled(row[key]))) return true
  const documents = ['photo', 'photos', 'documents', 'document_ids', 'pieces_jointes', 'fichiers']
  return documents.some((key) => filled(row[key]))
}

export function countPmtRealized(rows) {
  return (Array.isArray(rows) ? rows : []).filter(pmtRowIsMeasured).length
}

export function emptyForecastPmtRow(index) {
  return {
    id: index + 1,
    point: `P${index + 1}`,
    profil: '',
    position_codes: [],
    diametre_moyen_tache_mm: '',
    profondeur_macrotexture_mm: '',
    observation: '',
    observations: '',
    previsionnel: true,
  }
}

export function reconcileForecastRows(rows, plannedCount) {
  const source = Array.isArray(rows) ? rows.map((row) => ({ ...row })) : []
  const target = Number(plannedCount)
  if (!Number.isInteger(target) || target < 0) return source
  if (source.length < target) {
    const next = [...source]
    while (next.length < target) next.push(emptyForecastPmtRow(next.length))
    return next
  }
  const next = [...source]
  while (next.length > target && !pmtRowHasUsefulContent(next[next.length - 1])) next.pop()
  return next
}
