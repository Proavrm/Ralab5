/** Restitution des champs PLD déjà stockés. Aucune formule. */

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

export function pldContractCriteria(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  return {
    moduleDynMin: text(source.critere_module_dyn_min_mpa),
    source: text(source.source_criteres),
  }
}

export function pldEquipmentValue(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  return {
    equipment_id: source.equipment_id || null,
    equipment_code: text(source.equipment_code),
    materiel: text(source.materiel),
    equipment_snapshot: source.equipment_snapshot || null,
    equipment_snapshots: Array.isArray(source.equipment_snapshots) ? source.equipment_snapshots : null,
  }
}

export function pldEquipmentPatch(stored) {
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

export function pldSignedRealisation(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const rows = source.document_signatures?.applicable?.realisation
  if (!Array.isArray(rows)) return ''
  return rows.map((item) => item?.signature_display_name || item?.email).filter(Boolean).join(', ')
}
