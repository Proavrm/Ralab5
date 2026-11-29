import { num } from '@/components/essais/essaiFormUi'
import { normalizePositionCodes } from '@/lib/positionCodes'

export const PMT_NORME = 'NF EN 13036-1:2010'
export const PMT_INDICE = 'P 98-831-1'
export const PMT_RECOMMANDATION = {
  reference: 'NF EN 13036-1:2010 §5.4',
  texte: 'Au moins quatre essais ponctuels sur la surface contrôlée, réalisés par le même opérateur en des points sélectionnés au hasard.',
  blocage: false,
}

export const PMT_CRITERION_SOURCES = [
  { value: 'CCTP', label: 'CCTP' },
  { value: 'FTP', label: 'FTP' },
  { value: 'NORME', label: 'Norme ou référentiel' },
  { value: 'CLIENT', label: 'Exigence client' },
  { value: 'INTERNE', label: 'Objectif interne' },
  { value: 'AUTRE', label: 'Autre' },
]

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

function flag(value) {
  if (value === true || value === 1) return true
  const token = text(value).toLowerCase()
  return token === '1' || token === 'true' || token === 'oui' || token === 'actif'
}

function kept(value) {
  if (value == null) return ''
  return String(value).trim()
}

function keptConstat(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  const stored = {}
  ;['description', 'etat_apparent', 'anomalies'].forEach((slot) => {
    if (kept(value[slot])) stored[slot] = String(value[slot])
  })
  return Object.keys(stored).length ? stored : null
}

export function emptyPmtCriteria() {
  return {
    individuel: { actif: false, pmt_min_mm: '', source: '', reference: '' },
    moyenne: { actif: false, pmt_moyenne_min_mm: '', source: '', reference: '' },
    statistique: { actif: false, seuil_pmt_mm: '', proportion_min_pct: '', source: '', reference: '' },
  }
}

export function emptyPmtSurface(index = 0) {
  return {
    id: `s${index + 1}`,
    identification: '',
    partie_ouvrage: '',
    couche: '',
    nature_revetement: '',
    type_enrobe: '',
    reference_formulation: '',
    date_mise_en_oeuvre: '',
    nb_points_prevus: '',
    profils_prevus: '',
    positions_prevues: [],
    plan_uid: '',
    plan_reference: '',
    observations: '',
    criteres: emptyPmtCriteria(),
  }
}

export function emptyPmtMethod() {
  return {
    technicien_prevu: '',
    equipement_prevu: null,
    surfaces: [],
  }
}

export function emptyPreparationEssais() {
  return { version: 1, methodes: { PMT: emptyPmtMethod() } }
}

function normalizeRequirement(source, valueKeys) {
  const incoming = source && typeof source === 'object' ? source : {}
  const requirement = {
    actif: flag(incoming.actif),
    source: kept(incoming.source),
    reference: kept(incoming.reference),
  }
  valueKeys.forEach((key) => {
    requirement[key] = kept(incoming[key])
  })
  return requirement
}

function normalizeEquipment(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  const snapshot = value.equipment_snapshot && typeof value.equipment_snapshot === 'object'
    ? value.equipment_snapshot
    : null
  const keptEquipment = {
    equipment_id: value.equipment_id ?? null,
    equipment_code: kept(value.equipment_code),
    materiel: kept(value.materiel),
    exterieur: kept(value.exterieur),
    equipment_snapshot: snapshot,
  }
  if (!keptEquipment.equipment_id && !keptEquipment.equipment_code && !keptEquipment.materiel && !keptEquipment.exterieur && !snapshot) {
    return null
  }
  return keptEquipment
}

export function normalizePmtMethod(raw) {
  const source = objectValue(raw)
  const surfaces = Array.isArray(source.surfaces) ? source.surfaces : []
  return {
    technicien_prevu: kept(source.technicien_prevu),
    equipement_prevu: normalizeEquipment(source.equipement_prevu),
    surfaces: surfaces.map((item, index) => {
      const zone = item && typeof item === 'object' ? item : {}
      const criteria = zone.criteres && typeof zone.criteres === 'object' ? zone.criteres : {}
      return {
        ...emptyPmtSurface(index),
        id: text(zone.id) || `s${index + 1}`,
        identification: kept(zone.identification),
        partie_ouvrage: kept(zone.partie_ouvrage),
        couche: kept(zone.couche),
        nature_revetement: kept(zone.nature_revetement),
        type_enrobe: kept(zone.type_enrobe),
        reference_formulation: kept(zone.reference_formulation),
        date_mise_en_oeuvre: kept(zone.date_mise_en_oeuvre),
        nb_points_prevus: kept(zone.nb_points_prevus),
        profils_prevus: kept(zone.profils_prevus),
        positions_prevues: normalizePositionCodes(zone.positions_prevues),
        plan_uid: kept(zone.plan_uid),
        plan_reference: kept(zone.plan_reference),
        observations: kept(zone.observations),
        ...(keptConstat(zone.constat_visuel) ? { constat_visuel: keptConstat(zone.constat_visuel) } : {}),
        criteres: {
          individuel: normalizeRequirement(criteria.individuel, ['pmt_min_mm']),
          moyenne: normalizeRequirement(criteria.moyenne, ['pmt_moyenne_min_mm']),
          statistique: normalizeRequirement(criteria.statistique, ['seuil_pmt_mm', 'proportion_min_pct']),
        },
      }
    }),
  }
}

export function normalizePreparationEssais(raw) {
  const source = objectValue(raw)
  const methodes = source.methodes && typeof source.methodes === 'object' ? source.methodes : {}
  const normalized = {
    version: 1,
    methodes: { PMT: normalizePmtMethod(methodes.PMT) },
  }
  Object.keys(methodes).forEach((code) => {
    if (String(code).toUpperCase() === 'PMT') return
    normalized.methodes[code] = methodes[code]
  })
  return normalized
}

function surfaceHasContent(surface) {
  const scalars = [
    'identification', 'partie_ouvrage', 'couche', 'nature_revetement', 'type_enrobe',
    'reference_formulation', 'date_mise_en_oeuvre', 'nb_points_prevus', 'profils_prevus',
    'plan_uid', 'plan_reference', 'observations',
  ]
  if (scalars.some((key) => text(surface?.[key]))) return true
  if ((surface?.positions_prevues || []).length) return true
  return Object.values(surface?.criteres || {}).some((requirement) => {
    if (!requirement || typeof requirement !== 'object') return false
    if (requirement.actif) return true
    return Object.entries(requirement).some(([key, value]) => key !== 'actif' && text(value))
  })
}

export function pmtMethodHasContent(method) {
  if (!method || typeof method !== 'object') return false
  if (text(method.technicien_prevu) || method.equipement_prevu) return true
  return (method.surfaces || []).some(surfaceHasContent)
}

function contextText(record, keys) {
  const source = record && typeof record === 'object' ? record : {}
  for (const key of keys) {
    const value = text(source[key])
    if (value) return value
  }
  return ''
}

export function pmtPreparationDocument(intervention) {
  const record = intervention && typeof intervention === 'object' ? intervention : {}
  const observations = objectValue(record.observations)
  const stored = normalizePreparationEssais(observations.preparation_essais)
  const method = stored.methodes.PMT
  const technicianSaisi = text(method.technicien_prevu)
  return {
    code: 'PMT',
    famille: 'Macrotexture',
    norme: PMT_NORME,
    indice: PMT_INDICE,
    titre: 'Mesurage de la profondeur de macrotexture par technique volumétrique à la tache',
    recommandation_quatre_essais: { ...PMT_RECOMMANDATION },
    affaire_reference: contextText(record, ['affaire_reference', 'affaire_ref']),
    demande_reference: contextText(record, ['demande_reference', 'demande_ref']),
    chantier: contextText(record, ['chantier', 'site']),
    campagne_id: record.campagne_id || record.campaign_id || null,
    campagne_reference: contextText(record, ['campagne_reference', 'campaign_ref']),
    campagne_designation: contextText(record, ['campagne_designation', 'campaign_designation']),
    campagne_zone: contextText(record, ['campagne_zone', 'campaign_zone']),
    campagne_criteres_texte: contextText(record, ['campagne_criteres_texte', 'campaign_criteres']),
    campagne_essais: contextText(record, ['campagne_essais', 'campaign_essais']),
    intervention_id: record.intervention_id || record.uid || record.id || null,
    intervention_reference: contextText(record, ['intervention_reference', 'reference']),
    technicien_saisi: technicianSaisi,
    technicien_prevu: technicianSaisi || text(record.technicien),
    validateur_prevu: text(observations.responsable_referent),
    equipement_prevu: method.equipement_prevu,
    surfaces: method.surfaces,
    conditions_particulieres: text(observations.prep_contraintes_acces),
    nature_donnees: 'prevues',
    evaluation: 'reportee_pmt05',
  }
}

export function sheetHasPmtMeasurements(payload) {
  const rows = []
  if (Array.isArray(payload?.points_rows)) rows.push(...payload.points_rows)
  if (Array.isArray(payload?.points)) rows.push(...payload.points)
  return rows.some((row) => (
    num(row?.profondeur_macrotexture_mm) != null
    || num(row?.pmt_mm) != null
    || num(row?.diametre_moyen_tache_mm) != null
  ))
}

function uniqueFilled(surfaces, key) {
  const values = [...new Set((surfaces || []).map((surface) => text(surface?.[key])).filter(Boolean))]
  return values.length === 1 ? values[0] : ''
}

function canonical(value) {
  if (Array.isArray(value)) return `[${value.map((item) => canonical(item)).join(',')}]`
  if (value && typeof value === 'object') {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`).join(',')}}`
  }
  return JSON.stringify(value ?? null)
}

function contentSlice(document) {
  return {
    technicien_saisi: text(document?.technicien_saisi),
    equipement_prevu: document?.equipement_prevu || null,
    surfaces: document?.surfaces || [],
  }
}

function transmittedSlice(document) {
  return {
    ...contentSlice(document),
    technicien_prevu: text(document?.technicien_prevu),
    affaire_reference: text(document?.affaire_reference),
    demande_reference: text(document?.demande_reference),
    chantier: text(document?.chantier),
    campagne_reference: text(document?.campagne_reference),
    campagne_criteres_texte: text(document?.campagne_criteres_texte),
    campagne_essais: text(document?.campagne_essais),
    conditions_particulieres: text(document?.conditions_particulieres),
  }
}

function fillEmptyMeta(meta, document) {
  const next = { ...(meta || {}) }
  const surfaces = document?.surfaces || []
  const fill = (key, value) => {
    if (!text(next[key]) && text(value)) next[key] = value
  }
  fill('section_controlee', uniqueFilled(surfaces, 'partie_ouvrage'))
  fill('couche', uniqueFilled(surfaces, 'couche'))
  fill('numero_formule', uniqueFilled(surfaces, 'reference_formulation'))
  fill('date_mise_en_oeuvre', uniqueFilled(surfaces, 'date_mise_en_oeuvre'))
  fill('produit_controle', uniqueFilled(surfaces, 'nature_revetement') || uniqueFilled(surfaces, 'type_enrobe'))
  fill('operateur', document?.technicien_prevu)
  fill('emplacement', uniqueFilled(surfaces, 'identification'))
  return next
}

export function transmitPmtPreparation(payload, intervention) {
  const draft = payload && typeof payload === 'object' ? payload : {}
  if (sheetHasPmtMeasurements(draft)) return null
  const document = pmtPreparationDocument(intervention)
  const hasStoredPmt = draft?.preparation?.code === 'PMT'
  const emptySlice = canonical(contentSlice(null))
  const storedContent = canonical(contentSlice(draft.preparation))
  const nextContent = canonical(contentSlice(document))
  if (!hasStoredPmt && storedContent === emptySlice && nextContent === emptySlice) return null
  if (canonical(transmittedSlice(draft.preparation)) === canonical(transmittedSlice(document))) return null
  return {
    ...draft,
    preparation: document,
    preparation_applied: true,
    meta: fillEmptyMeta(draft.meta, document),
  }
}

export function pmtQualificationGap(assessments) {
  const rows = Array.isArray(assessments) ? assessments : []
  if (!rows.length) return { status: 'non_verifiee', label: 'Qualification non vérifiée' }
  const match = rows.find((row) => {
    const reference = text(row?.reference).toLowerCase().replace(/\s+/g, '')
    const label = text(row?.competency_label || row?.label).toLowerCase()
    const code = text(row?.code || row?.competency_code).toUpperCase()
    return code === 'PMT' || reference.includes('13036') || label.includes('macrotexture')
  })
  if (!match) return { status: 'ecart', label: 'Compétence non enregistrée' }
  return { status: 'enregistre', label: match.level_label || match.level_code || 'Qualification enregistrée' }
}

export const OBSOLETE_PMT_LOCAL_KEYS = [
  'ralab5_pmt_model_definitions_v1',
  'ralab5_pmt_work_documents_v1',
  'ralab5_pmt_rapport_models_v1',
  'ralab5_pmt_runtime_publication_v1',
]

export function clearObsoletePmtLocalDrafts() {
  if (typeof localStorage === 'undefined') return
  OBSOLETE_PMT_LOCAL_KEYS.forEach((key) => localStorage.removeItem(key))
}
