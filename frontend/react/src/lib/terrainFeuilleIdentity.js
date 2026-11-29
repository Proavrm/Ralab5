export function isUnsavedFeuilleUid(uid) {
  const value = String(uid || '').trim()
  return !value || value === 'new'
}

export function parsePositiveId(value) {
  const parsed = Number.parseInt(String(value ?? ''), 10)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null
}

export function terrainSavePlan({ uid, interventionId } = {}) {
  if (!isUnsavedFeuilleUid(uid)) return 'update'
  if (parsePositiveId(interventionId)) return 'create'
  return 'refuse'
}

export function officialTerrainFeuilleReference(source) {
  if (!source || typeof source !== 'object') return ''
  const direct = String(source.reference || '').trim()
  if (direct) return direct
  const row = source.subject_row
  if (row && typeof row === 'object') return String(row.reference || '').trim()
  return ''
}
