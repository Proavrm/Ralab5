/** Restitution des champs PL déjà stockés. Aucune formule. */

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

export function plContractCriteria(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  return {
    ev2Min: text(source.critere_ev2_min_mpa),
    ratioMax: text(source.critere_rapport_ev2_ev1_max),
    source: text(source.source_criteres),
  }
}

export function plEquipmentValue(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  return {
    equipment_id: source.equipment_id || null,
    equipment_code: text(source.equipment_code),
    materiel: text(source.materiel),
    equipment_snapshot: source.equipment_snapshot || null,
    equipment_snapshots: Array.isArray(source.equipment_snapshots) ? source.equipment_snapshots : null,
  }
}

export function plEquipmentPatch(stored) {
  if (!stored || typeof stored !== 'object') {
    return {
      equipment_id: null,
      equipment_code: '',
      materiel: '',
      equipment_snapshot: null,
      equipment_snapshots: null,
    }
  }
  return {
    equipment_id: stored.equipment_id || null,
    equipment_code: text(stored.equipment_code),
    materiel: text(stored.materiel || stored.exterieur),
    equipment_snapshot: stored.equipment_snapshot || null,
    equipment_snapshots: Array.isArray(stored.equipment_snapshots) ? stored.equipment_snapshots : null,
  }
}

export function plSignedRealisation(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const rows = source.document_signatures?.applicable?.realisation
  if (!Array.isArray(rows)) return ''
  return rows.map((item) => item?.signature_display_name || item?.email).filter(Boolean).join(', ')
}
