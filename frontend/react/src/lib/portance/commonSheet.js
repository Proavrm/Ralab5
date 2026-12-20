/** Présentation commune Portance. Aucune formule de plaque, Dynaplaque ou Westergaard. */

import { businessPointLabel } from '../pointMetier.js'

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

function frenchDate(value) {
  const match = text(value).match(/^(\d{4})-(\d{2})-(\d{2})/)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : ''
}

export function portanceDateHint(stored, planned) {
  if (text(stored)) return ''
  const plannedLabel = frenchDate(planned)
  if (!plannedLabel) return ''
  return `Date prévisionnelle ${plannedLabel}. Elle n'est pas la date d'essai.`
}

export function portanceConclusionLabel(value) {
  if (value === 'conforme') return 'Conforme'
  if (value === 'non_conforme') return 'Non conforme'
  if (value === 'non_applicable') return 'Non applicable'
  if (value === 'provisoire') return 'Synthèse provisoire'
  return 'Non évaluée'
}

export function experimentalStdev(values) {
  const numbers = (values || []).map(Number).filter((value) => Number.isFinite(value))
  if (numbers.length < 2) return null
  const mean = numbers.reduce((sum, value) => sum + value, 0) / numbers.length
  const variance = numbers.reduce((sum, value) => sum + ((value - mean) ** 2), 0) / (numbers.length - 1)
  return Math.sqrt(variance)
}

function zoneKey(row) {
  return text(row?.zone_id) || ''
}

export function portanceReportStats(points, readValue, unit) {
  const grouped = portanceZoneStats(points, readValue)
  const asSummary = (row) => ({
    count: row.count,
    mean: row.mean,
    min: row.min,
    max: row.max,
    stdev: row.stdev,
    unit,
    digits: 1,
  })
  if (grouped.rows.length === 1) return { summary: asSummary(grouped.rows[0]), surfaceStats: [] }
  if (!grouped.rows.length) return { summary: { count: 0, unit, digits: 1 }, surfaceStats: [] }
  return {
    summary: null,
    surfaceStats: grouped.rows.map((row) => ({
      ...asSummary(row),
      title: row.zone ? `ZONE ${row.zone}` : 'POPULATION',
    })),
  }
}

export function usablePortanceNumber(value) {
  if (value == null || value === '') return null
  if (typeof value === 'string' && !value.trim()) return null
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric : null
}

export function usablePortanceValues(points, readValue) {
  return (Array.isArray(points) ? points : [])
    .map((row) => usablePortanceNumber(readValue(row)))
    .filter((value) => value != null)
}

export function rawAcquisitionOffered(methodCode) {
  return methodCode === 'PL'
}

export function portanceZoneStats(points, readValue) {
  const groups = new Map()
  ;(Array.isArray(points) ? points : []).forEach((row) => {
    const numeric = usablePortanceNumber(readValue(row))
    if (numeric == null) return
    const key = zoneKey(row)
    const bucket = groups.get(key) || []
    bucket.push(numeric)
    groups.set(key, bucket)
  })
  const rows = [...groups.entries()].map(([zone, values]) => ({
    zone,
    count: values.length,
    mean: values.reduce((sum, value) => sum + value, 0) / values.length,
    min: Math.min(...values),
    max: Math.max(...values),
    stdev: experimentalStdev(values),
  }))
  return {
    mixed: rows.length > 1,
    rows,
  }
}

export function provenanceCaption(mode) {
  if (mode === 'mesures_brutes') return 'Mode mesures brutes : le résultat retenu est celui de la sollicitation désignée.'
  return 'Mode résultats saisis : les valeurs de résultat sont saisies.'
}

export function repeatedValidity(points, readValidity) {
  const labels = (Array.isArray(points) ? points : [])
    .map((row) => text(readValidity(row)))
    .filter(Boolean)
  if (!labels.length) return { uniform: '', exceptions: [] }
  const first = labels[0]
  if (labels.every((label) => label === first)) return { uniform: first, exceptions: [] }
  return { uniform: '', exceptions: labels }
}

export function plCriteriaRecords(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  if (Array.isArray(source.criteres_figes) && source.criteres_figes.length) {
    return source.criteres_figes.map((row) => ({ ...row }))
  }
  const origin = text(source.source_criteres)
  const reference = text(source.critere_reference) || origin
  return [
    {
      id: 'ev2',
      actif: text(source.critere_ev2_min_mpa) !== '',
      designation: 'EV2 minimal',
      seuil: text(source.critere_ev2_min_mpa),
      unite: 'MPa',
      source: origin,
      reference,
    },
    {
      id: 'ratio',
      actif: text(source.critere_rapport_ev2_ev1_max) !== '',
      designation: 'Rapport EV2/EV1 maximal',
      seuil: text(source.critere_rapport_ev2_ev1_max),
      unite: '',
      source: origin,
      reference,
    },
  ]
}

export function applyPlCriterion(payload, id, patch) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const records = plCriteriaRecords(source).map((row) => (row.id === id ? { ...row, ...patch } : row))
  const ev2 = records.find((row) => row.id === 'ev2') || {}
  const ratio = records.find((row) => row.id === 'ratio') || {}
  const sharedSource = text(patch.source) || text(ev2.source) || text(source.source_criteres)
  return {
    ...source,
    source_criteres: sharedSource,
    critere_reference: text(ev2.reference) || text(ratio.reference),
    critere_ev2_min_mpa: text(ev2.seuil),
    critere_rapport_ev2_ev1_max: text(ratio.seuil),
    criteres_activation: {
      ev2: Boolean(ev2.actif),
      ratio: Boolean(ratio.actif),
    },
    criteres_figes: records,
  }
}

export function activeThreshold(payload, id, value) {
  const flags = payload?.criteres_activation
  if (flags && Object.prototype.hasOwnProperty.call(flags, id) && flags[id] === false) return ''
  return value
}

export const IMPLANTATION_PORTANCE_NOTE = 'Aucune implantation n’est associée à cette feuille.'

const ACTIONABLE_POINT_STATUTS = new Set(['execute', 'deplace', 'non_realise'])

export function portancePointCaption(row, { method = '', interventionReference = '' } = {}) {
  const stored = String(row?.point_no || row?.point || row?.essai_no || '').trim()
  if (row?.numero_permanent) {
    return businessPointLabel({
      method,
      interventionReference,
      point: stored || row.numero_permanent,
    })
  }
  return stored
}

export function distinctMeasureIdentification(row) {
  const identification = text(row?.identification_mesure)
  if (!identification) return false
  if (identification === text(row?.localisation)) return false
  if (identification === text(row?.point_no) || identification === text(row?.point)) return false
  return true
}

export function portanceMetaVisibility(points, zones) {
  const rows = Array.isArray(points) ? points : []
  const showZone = (zones || []).length > 0 || rows.some((row) => String(row?.zone_id || '').trim())
  const showIdentification = rows.some((row) => distinctMeasureIdentification(row))
  const showStatut = rows.some((row) => ACTIONABLE_POINT_STATUTS.has(String(row?.statut_point || '').trim()))
  return { showZone, showIdentification, showStatut }
}

export function criterionEvaluationState(record, points) {
  if (!record || record.actif === false || !text(record.seuil)) return 'non_evaluee'
  const judged = (Array.isArray(points) ? points : [])
    .map((row) => row?.conformite)
    .filter((value) => value === 'conforme' || value === 'non_conforme')
  if (!judged.length) return 'non_evaluee'
  return judged.includes('non_conforme') ? 'non_conforme' : 'conforme'
}

export function reportedConformityShare(records, points) {
  const applicable = (records || []).some((row) => {
    const state = row?.state || criterionEvaluationState(row, points)
    return state === 'conforme' || state === 'non_conforme'
  })
  return applicable ? conformityShareText(points) : ''
}

export function conformityShareText(points) {
  const rows = (Array.isArray(points) ? points : [])
    .filter((row) => row?.conformite === 'conforme' || row?.conformite === 'non_conforme')
  if (!rows.length) return ''
  const reached = rows.filter((row) => row.conformite === 'conforme').length
  const percent = Math.round((reached / rows.length) * 100)
  return `${reached}/${rows.length}, soit ${percent} %`
}

export function shownTechnicalValidity(payload, labels) {
  const documented = text(payload?.validite_documentee)
  if (documented) return labels?.[documented] || documented
  const computed = text(payload?.validite)
  return labels?.[computed] || ''
}

export function availableRequirement(payload, keys) {
  const preparation = payload?.preparation && typeof payload.preparation === 'object' ? payload.preparation : {}
  const criteria = preparation.criteres && typeof preparation.criteres === 'object' ? preparation.criteres : {}
  const reference = text(criteria.reference) || text(preparation.campagne_criteres_texte)
  const seuil = (keys || []).map((key) => text(criteria[key])).find(Boolean) || ''
  return { seuil, reference }
}
