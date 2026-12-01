import { evaluatePmtPoint, summarizePmtSheet } from './engine.js'

/** Chiffres + un seul séparateur décimal ; s’arrête au premier caractère non numérique (ex. « 25000 m³ » → « 25000 »). */
export function sanitizePmtNumberFieldInput(raw) {
  if (raw == null || raw === '') return ''
  const s = String(raw).replace(/[\s\u00a0]/g, '')
  let out = ''
  let sep = false
  for (const ch of s) {
    if (ch >= '0' && ch <= '9') {
      out += ch
    } else if ((ch === '.' || ch === ',') && !sep) {
      sep = true
      out += out === '' ? '0.' : '.'
    } else {
      break
    }
  }
  return out
}

export function parsePmtNumericValue(value) {
  if (value == null || value === '') return null
  const normalized = String(value).replace(/[\s\u00a0]/g, '').replace(',', '.')
  const parsed = Number(normalized)
  return Number.isFinite(parsed) ? parsed : null
}

export function individualPmtForDisplay(row, commonVolume) {
  const evaluated = evaluatePmtPoint(row, commonVolume)
  if (evaluated?.pmt != null && (evaluated.exploitable || evaluated.historique)) return evaluated.pmt
  const stored = row?.profondeur_macrotexture_mm
  return stored == null ? '' : stored
}

export function summarizePmtRows(rows = [], criteres = null, options = {}) {
  const summary = summarizePmtSheet(rows, { ...options, criteres })
  return {
    points: summary.mesures,
    profondeur_macrotexture_generale_mm: summary.moyenne,
    min_pmt_mm: summary.minimum,
    max_pmt_mm: summary.maximum,
    ecart_type_mm: summary.ecart_type,
    ecart_type_convention: summary.ecart_type_convention,
    pourcentage_valeurs_conformes: null,
    conformite: summary.conformite,
    conclusion_criteres: summary.conclusion_criteres,
    portee: summary.portee,
    synthese_unique: summary.synthese_unique,
    par_surface: summary.par_surface,
    criteres: summary.criteres,
    evaluation: summary.evaluation,
    evaluations: summary.evaluations,
    recommandation_54: summary.recommandation_54,
    moteur: summary.moteur,
  }
}

export function isPmtNonConforme(summary = {}, minConformityPct = null) {
  const pct = parsePmtNumericValue(summary?.pourcentage_valeurs_conformes)
  const minPct = parsePmtNumericValue(minConformityPct)
  if (pct == null || minPct == null) return false
  return pct < minPct
}
