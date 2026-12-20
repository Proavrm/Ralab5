/** Restitution des champs WES déjà stockés. Aucune formule. */

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

export function wesContractCriteria(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  return {
    kwMin: text(source.critere_kw_min),
    source: text(source.source_criteres),
  }
}

export function wesCriteriaRecords(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  if (Array.isArray(source.criteres_figes) && source.criteres_figes.length) {
    return source.criteres_figes.map((row) => ({ ...row }))
  }
  const origin = text(source.source_criteres)
  const reference = text(source.critere_reference) || origin
  return [
    {
      id: 'kw',
      actif: text(source.critere_kw_min) !== '',
      designation: 'Kw minimal',
      seuil: text(source.critere_kw_min),
      unite: 'MPa/m',
      source: origin,
      reference,
    },
  ]
}

export function applyWesCriterion(payload, id, patch) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const records = wesCriteriaRecords(source).map((row) => (row.id === id ? { ...row, ...patch } : row))
  const kw = records.find((row) => row.id === 'kw') || {}
  const sharedSource = text(patch.source) || text(kw.source) || text(source.source_criteres)
  return {
    ...source,
    source_criteres: sharedSource,
    critere_reference: text(kw.reference),
    critere_kw_min: text(kw.seuil),
    criteres_activation: {
      ...(source.criteres_activation && typeof source.criteres_activation === 'object' ? source.criteres_activation : {}),
      kw: Boolean(kw.actif),
    },
    criteres_figes: records,
  }
}

export function wesEquipmentValue(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  return {
    equipment_id: source.equipment_id || null,
    equipment_code: text(source.equipment_code),
    materiel: text(source.materiel),
    equipment_snapshot: source.equipment_snapshot || null,
    equipment_snapshots: Array.isArray(source.equipment_snapshots) ? source.equipment_snapshots : null,
  }
}

export function wesEquipmentPatch(stored) {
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

export function wesSignedRealisation(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const rows = source.document_signatures?.applicable?.realisation
  if (!Array.isArray(rows)) return ''
  return rows.map((item) => item?.signature_display_name || item?.email).filter(Boolean).join(', ')
}

export function wesProduitValues(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  return {
    lieu_production: text(source.lieu_production),
    ftp_lien: source.ftp_lien && typeof source.ftp_lien === 'object' ? source.ftp_lien : null,
    ftp_caracteristiques: Array.isArray(source.ftp_caracteristiques) ? source.ftp_caracteristiques : [],
    ftp_identifiant: text(source.ftp_identifiant),
    ftp_version: text(source.ftp_version),
    produit_controle: text(source.produit_controle),
    formulation_produit: text(source.formulation_produit),
    nature_materiau: text(source.nature_materiau),
    granularite: text(source.granularite),
    partie_ouvrage: text(source.partie_ouvrage),
    couche: text(source.couche),
    epaisseur_prevue: text(source.epaisseur_prevue),
    epaisseur_reelle: text(source.epaisseur_reelle),
    epaisseur_couche: text(source.epaisseur_couche),
    date_mise_en_oeuvre: text(source.date_mise_en_oeuvre),
    description_visuelle: text(source.description_visuelle),
    constat_visuel: source.constat_visuel && typeof source.constat_visuel === 'object' ? source.constat_visuel : null,
  }
}
