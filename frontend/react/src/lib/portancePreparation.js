import { num } from '@/components/essais/essaiFormUi'
import { PORTANCE_METHODS } from '@/lib/portanceFamily'

export const PORTANCE_POINT_STATUTS = [
  { id: 'previsionnel', label: 'Prévisionnel' },
  { id: 'execute', label: 'Exécuté' },
  { id: 'supplementaire', label: 'Supplémentaire' },
  { id: 'deplace', label: 'Déplacé' },
  { id: 'non_realise', label: 'Non réalisé' },
]

const MEASUREMENT_KEY = {
  PL: 'ev2_mpa',
  PLD: 'module_dyn_mpa',
  WES: 'kw_mpa_m',
}

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

function objectValue(value) {
  if (value && typeof value === 'object' && !Array.isArray(value)) return value
  if (typeof value === 'string' && value.trim()) {
    try {
      const parsed = JSON.parse(value)
      return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
    } catch {
      return {}
    }
  }
  return {}
}

export function isPortanceCode(code) {
  return Boolean(PORTANCE_METHODS[String(code || '').trim().toUpperCase()])
}

export function emptyMethodCriteria() {
  return {
    PL: { objectif_ev2: '', rapport_ev2_ev1_max: '', reference: '' },
    PLD: { objectif_module_dyn: '', reference: '' },
    WES: { objectif_kw: '', reference: '' },
  }
}

export function emptyPortanceZone(index = 0) {
  return {
    id: `z${index + 1}`,
    identification: '',
    partie_ouvrage: '',
    couche: '',
    nature_materiau: '',
    epaisseur: '',
    methode: '',
    objectif: '',
    rapport_ev2_ev1_max: '',
    critere_reference: '',
    frequence: '',
    nb_points_prevus: '',
    plan_uid: '',
    plan_reference: '',
    observations: '',
    points: [],
  }
}

export function emptyPortancePreparation() {
  return {
    criteres: emptyMethodCriteria(),
    zones: [],
    equipements_prevus: { PL: null, PLD: null, WES: null },
  }
}

export function normalizePointStatut(value) {
  const token = text(value).toLowerCase().replace('é', 'e').replace('è', 'e')
  const known = PORTANCE_POINT_STATUTS.some((item) => item.id === token.replace(' ', '_'))
  if (token === 'non realise' || token === 'non_realise') return 'non_realise'
  return known ? token.replace(' ', '_') : 'previsionnel'
}

export function normalizePortancePreparation(raw) {
  const source = objectValue(raw)
  const criteres = emptyMethodCriteria()
  const incoming = objectValue(source.criteres)
  for (const code of Object.keys(criteres)) {
    criteres[code] = { ...criteres[code], ...objectValue(incoming[code]) }
  }
  const zones = Array.isArray(source.zones) ? source.zones.map((item, index) => {
    const zone = item && typeof item === 'object' ? item : {}
    return {
      ...emptyPortanceZone(index),
      ...zone,
      id: text(zone.id) || `z${index + 1}`,
      methode: text(zone.methode).toUpperCase(),
      points: Array.isArray(zone.points) ? zone.points.map((point, pointIndex) => ({
        id: text(point?.id) || `p${index + 1}-${pointIndex + 1}`,
        code: text(point?.code) || String(pointIndex + 1),
        statut: normalizePointStatut(point?.statut),
      })) : [],
    }
  }) : []
  const equipment = objectValue(source.equipements_prevus)
  return {
    criteres,
    zones,
    equipements_prevus: {
      PL: equipment.PL || null,
      PLD: equipment.PLD || null,
      WES: equipment.WES || null,
    },
  }
}

export function payloadHasMeasurements(payload, code) {
  const key = MEASUREMENT_KEY[String(code || '').toUpperCase()]
  if (!key) return false
  return (payload?.points || []).some((row) => num(row?.[key]) != null)
}

function uniqueFilled(zones, key) {
  const values = [...new Set(zones.map((zone) => text(zone?.[key])).filter(Boolean))]
  return values.length === 1 ? values[0] : ''
}

function methodObjective(criteria, code) {
  if (code === 'PL') return text(criteria?.objectif_ev2)
  if (code === 'PLD') return text(criteria?.objectif_module_dyn)
  if (code === 'WES') return text(criteria?.objectif_kw)
  return ''
}

export function preparationFromIntervention(intervention, code) {
  const row = intervention && typeof intervention === 'object' ? intervention : {}
  const observations = objectValue(row.observations)
  const preparation = normalizePortancePreparation(observations.portance_preparation)
  const normalized = String(code || '').trim().toUpperCase()
  const method = PORTANCE_METHODS[normalized]
  const zones = preparation.zones.filter((zone) => zone.methode === normalized)
  return {
    code: normalized,
    famille: method?.label ? 'Portance et déformabilité des plates-formes' : '',
    norme: method?.norme || '',
    grandeur: method?.grandeur || '',
    unite: method?.unit || '',
    affaire_reference: text(row.affaire_reference || row.affaire_ref),
    demande_reference: text(row.demande_reference || row.demande_ref),
    chantier: text(row.chantier || row.site),
    campagne_id: row.campagne_id || row.campaign_id || null,
    campagne_reference: text(row.campaign_ref),
    campagne_designation: text(row.campaign_designation),
    campagne_zone: text(row.campaign_zone),
    campagne_criteres_texte: text(row.campaign_criteres),
    campagne_essais: text(row.campaign_essais),
    intervention_id: row.uid || row.id || null,
    intervention_reference: text(row.reference),
    technicien_prevu: text(row.technicien),
    validateur_prevu: text(observations.responsable_referent),
    criteres: preparation.criteres[normalized] || {},
    zones,
    equipement_prevu: preparation.equipements_prevus[normalized] || null,
    conditions_particulieres: text(observations.prep_contraintes_acces),
  }
}

export function preparationHasContent(preparation) {
  if (!preparation || typeof preparation !== 'object') return false
  const criteria = preparation.criteres || {}
  const hasCriteria = Object.values(criteria).some((value) => text(value))
  return hasCriteria || (preparation.zones || []).length > 0 || Boolean(preparation.equipement_prevu)
}

function plannedPoints(zones) {
  const rows = []
  zones.forEach((zone) => {
    const declared = (zone.points || []).filter((point) => text(point.code))
    const count = Number.parseInt(zone.nb_points_prevus, 10)
    const missing = Number.isInteger(count) && count > declared.length ? count - declared.length : 0
    const points = declared.concat(Array.from({ length: missing }, (_, index) => ({
      id: `${zone.id}-auto-${index + 1}`,
      code: String(declared.length + index + 1),
      statut: 'previsionnel',
    })))
    points.forEach((point) => rows.push({ zone, point }))
  })
  return rows
}

function pointsAreBlank(points, code) {
  const key = MEASUREMENT_KEY[code]
  return (points || []).every((row) => (
    num(row?.[key]) == null
    && !text(row?.localisation)
    && !text(row?.observation)
    && !text(row?.zone_id)
  ))
}

const SHEET_PROGRAMMING_KEYS = [
  'date_prevue',
  'date_fin_prevue',
  'heure_debut',
  'heure_fin',
  'technicien_prevu',
  'equipement_prevu',
  'instructions',
  'nb_points_prevus',
]

function keepSheetProgramming(incoming, previous) {
  const kept = { ...incoming }
  const prior = previous && typeof previous === 'object' ? previous : {}
  SHEET_PROGRAMMING_KEYS.forEach((key) => {
    if (key === 'equipement_prevu') {
      if (prior.equipement_prevu) kept.equipement_prevu = prior.equipement_prevu
      return
    }
    if (text(prior[key])) kept[key] = prior[key]
  })
  return kept
}

export function applyPortancePreparation(payload, intervention, code) {
  const normalized = String(code || '').trim().toUpperCase()
  const draft = payload && typeof payload === 'object' ? { ...payload } : {}
  if (draft.preparation_applied || !isPortanceCode(normalized)) return draft
  const preparation = keepSheetProgramming(
    preparationFromIntervention(intervention, normalized),
    draft.preparation,
  )
  if (!preparationHasContent(preparation)) return { ...draft, preparation }
  const zones = preparation.zones
  const zoneObjective = uniqueFilled(zones, 'objectif')
  const objective = zoneObjective || methodObjective(preparation.criteres, normalized)
  const conflictingObjectives = new Set(zones.map((zone) => text(zone.objectif)).filter(Boolean)).size > 1
  const reference = uniqueFilled(zones, 'critere_reference') || text(preparation.criteres.reference) || text(preparation.campagne_criteres_texte)
  const next = {
    ...draft,
    preparation,
    preparation_applied: true,
    technicien_prevu: preparation.technicien_prevu,
    validateur_prevu: preparation.validateur_prevu,
    equipement_prevu: preparation.equipement_prevu,
    conditions_particulieres: draft.conditions_particulieres || preparation.conditions_particulieres,
    partie_ouvrage: draft.partie_ouvrage || uniqueFilled(zones, 'partie_ouvrage'),
    nature_materiau: draft.nature_materiau || uniqueFilled(zones, 'nature_materiau'),
    couche: draft.couche || uniqueFilled(zones, 'couche'),
    epaisseur_prevue: draft.epaisseur_prevue || uniqueFilled(zones, 'epaisseur'),
    source_criteres: draft.source_criteres || reference,
  }
  if (!conflictingObjectives) {
    if (normalized === 'PL') {
      if (!text(next.critere_ev2_min_mpa)) next.critere_ev2_min_mpa = objective
      if (!text(next.critere_rapport_ev2_ev1_max)) {
        next.critere_rapport_ev2_ev1_max = uniqueFilled(zones, 'rapport_ev2_ev1_max') || text(preparation.criteres.rapport_ev2_ev1_max)
      }
    }
    if (normalized === 'PLD' && !text(next.critere_module_dyn_min_mpa)) next.critere_module_dyn_min_mpa = objective
    if (normalized === 'WES' && !text(next.critere_kw_min)) next.critere_kw_min = objective
  }
  const planned = plannedPoints(zones)
  if (planned.length && pointsAreBlank(next.points, normalized)) {
    next.points = planned.map(({ zone, point }, index) => ({
      ...(next.points?.[0] ? { ...next.points[0], id: index + 1 } : { id: index + 1 }),
      point_no: point.code,
      localisation: zone.identification,
      zone_id: zone.id,
      statut_point: point.statut,
      zone_objectif: zone.objectif,
      zone_critere_reference: zone.critere_reference,
      observation: '',
    }))
  }
  const plannedEquipment = preparation.equipement_prevu
  if (plannedEquipment && !next.equipment_id && !text(next.materiel)) {
    next.equipment_id = plannedEquipment.equipment_id || null
    next.equipment_code = plannedEquipment.equipment_code || ''
    next.equipment_snapshot = plannedEquipment.equipment_snapshot || null
    next.materiel = plannedEquipment.materiel || plannedEquipment.exterieur || ''
  }
  return next
}

export function qualificationGap(assessments, code) {
  const normalized = String(code || '').trim().toUpperCase()
  const rows = Array.isArray(assessments) ? assessments : []
  const match = rows.find((row) => {
    const reference = text(row?.reference).toLowerCase().replace(/\s+/g, '')
    const label = text(row?.competency_label || row?.label).toLowerCase()
    if (normalized === 'WES') return reference.includes('94-117-3') || label.includes('westergaard')
    if (normalized === 'PLD') return reference.includes('94-117-2') || label.includes('dynaplaque')
    if (normalized === 'PL') {
      return reference.includes('94-117-1') || (label.includes('plaque') && !label.includes('dynaplaque') && !label.includes('westergaard'))
    }
    return false
  })
  if (!rows.length) return { status: 'non_verifiee', label: 'Qualification non vérifiée' }
  if (!match) return { status: 'ecart', label: 'Compétence non enregistrée' }
  return { status: 'enregistre', label: match.level_label || match.level_code || 'Qualification enregistrée' }
}

export function portanceFromSheetPayloads(base, sheets) {
  const source = Array.isArray(sheets) ? sheets : []
  const next = normalizePortancePreparation(base)
  const replaced = new Set()
  const zones = []
  source.forEach((sheet) => {
    const code = text(sheet?.code).toUpperCase()
    const preparation = sheet?.payload?.preparation
    const sheetZones = Array.isArray(preparation?.zones) ? preparation.zones : []
    if (!isPortanceCode(code) || !sheetZones.length) return
    replaced.add(code)
    sheetZones.forEach((zone) => zones.push({ ...zone, methode: text(zone?.methode).toUpperCase() || code }))
    const flat = preparation?.criteres && typeof preparation.criteres === 'object' && !Array.isArray(preparation.criteres)
      ? preparation.criteres
      : {}
    if (Object.values(flat).some((value) => text(value))) {
      next.criteres[code] = { ...next.criteres[code], ...flat }
    }
    if (preparation?.equipement_prevu) next.equipements_prevus[code] = preparation.equipement_prevu
  })
  if (!replaced.size) return normalizePortancePreparation(base)
  next.zones.forEach((zone) => {
    if (!replaced.has(text(zone.methode).toUpperCase())) zones.push(zone)
  })
  return normalizePortancePreparation({ ...next, zones })
}
