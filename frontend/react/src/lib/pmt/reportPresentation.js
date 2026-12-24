import { storedPmtConstats } from '../constatVisuel.js'
import { combinedVisualDescription } from '../ftp/sheetCascade.js'
import { sheetPointLabel } from '../pointMetier.js'
import { summarizePmtRows } from './compute.js'
import { realizationNormLabel } from '../normativeReferences.js'

const CRITERION_SOURCE_LABELS = {
  CCTP: 'CCTP',
  FTP: 'FTP',
  NORME: 'Norme ou référentiel',
  CLIENT: 'Exigence client',
  INTERNE: 'Objectif interne',
  AUTRE: 'Autre',
}

function criterionSourceLabel(value) {
  const raw = text(value)
  return CRITERION_SOURCE_LABELS[raw.toUpperCase()] || raw
}

const ROWS_PER_PAGE = 22

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

export function formatFrenchDate(value) {
  const raw = text(value)
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`
  return raw
}

export function formatFrenchPeriod(start, end, startHour = '', endHour = '') {
  const from = formatFrenchDate(start)
  const to = formatFrenchDate(end)
  const fromHour = text(startHour)
  const toHour = text(endHour)
  const left = [from, fromHour].filter(Boolean).join(' ')
  const right = [to, toHour].filter(Boolean).join(' ')
  if (left && right && left !== right) return `${left} – ${right}`
  return left || right
}

function fabricationDesignation(meta) {
  const frozen = text(meta?.lieu_fabrication_designation)
  if (frozen) return frozen
  return text(meta?.lieu_fabrication)
}

export function formatStoredNumber(value) {
  const raw = text(value).replace(/\s/g, '').replace(',', '.')
  if (!raw) return ''
  const parsed = Number(raw)
  if (!Number.isFinite(parsed)) return text(value)
  const fraction = raw.includes('.') ? raw.split('.')[1].length : 0
  return new Intl.NumberFormat('fr-FR', {
    maximumFractionDigits: Math.min(fraction, 6),
    minimumFractionDigits: 0,
  }).format(parsed)
}

export function formatPmtReportNumber(value) {
  const raw = text(value).replace(/\s/g, '').replace(',', '.')
  if (!raw) return ''
  const parsed = Number(raw)
  if (!Number.isFinite(parsed)) return text(value)
  return new Intl.NumberFormat('fr-FR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(parsed)
}

function historicalStatistics(meta) {
  const provenance = meta?.provenance?.statistiques_historiques
  const imported = meta?.statistiques_historiques
  const archived = meta?.synthese_source
  const source = provenance && typeof provenance === 'object'
    ? provenance
    : (imported && typeof imported === 'object'
      ? imported
      : (archived && typeof archived === 'object' ? archived : null))
  if (!source) return null
  return {
    count: source.nombre_mesures ?? source.nombre_essais ?? '',
    meanMm: source.profondeur_moyenne_mm ?? source.pmt_moyenne_mm ?? '',
    conformityPercent: source.pourcentage_valeurs_conformes ?? '',
    minMm: source.pmt_min_mm ?? '',
    maxMm: source.pmt_max_mm ?? '',
    spreadMm: source.pmt_ecart_type_mm ?? '',
    note: text(source.interpretation) || 'Statistiques lues dans le fichier source. Elles ne constituent pas une conformité vérifiée par RaLab5.',
  }
}

export function pmtMeasurementRows(payload, feuille) {
  if (Array.isArray(payload?.points_rows)) return payload.points_rows
  if (feuille?.historical && Array.isArray(feuille?.points)) return feuille.points
  return []
}

function storedDiameter(row) {
  return row?.diametre_moyen_utilise_mm
    || row?.diametre_moyen_calcule_mm
    || row?.diametre_moyen_saisi_mm
    || row?.diametre_moyen_tache_mm
    || row?.diameter
    || ''
}

function storedVolume(row) {
  const specific = text(row?.volume_specifique_mm3)
  if (specific) return specific
  return text(row?.volume_utilise_mm3)
}

function storedDepth(row) {
  return row?.profondeur_macrotexture_mm ?? row?.pmt_mm ?? row?.textureDepth ?? ''
}

function rowHasResult(row) {
  return [storedDepth(row), storedDiameter(row), storedVolume(row)].some((value) => text(value) !== '')
}

function operatorNames(meta, payload, feuille) {
  const listed = Array.isArray(meta.operateurs) ? meta.operateurs.map((item) => text(item)).filter(Boolean) : []
  if (listed.length) return listed.join(', ')
  return text(meta.operateur) || text(payload?.operateur) || text(feuille?.operateur)
}

function activeCriteria(meta, resume) {
  const source = meta?.criteres && typeof meta.criteres === 'object' ? meta.criteres : {}
  const evaluation = resume?.evaluation && typeof resume.evaluation === 'object' ? resume.evaluation : {}
  const definitions = [
    ['individuel', 'Individuel', (item) => (text(item?.pmt_min_mm) ? `≥ ${formatPmtReportNumber(item.pmt_min_mm)} mm` : '')],
    ['moyenne', 'Moyenne', (item) => (text(item?.pmt_moyenne_min_mm) ? `≥ ${formatPmtReportNumber(item.pmt_moyenne_min_mm)} mm` : '')],
    ['statistique', 'Proportion', (item) => {
      const threshold = text(item?.seuil_pmt_mm)
      const proportion = text(item?.proportion_min_pct)
      if (!threshold && !proportion) return ''
      return [threshold ? `≥ ${formatPmtReportNumber(threshold)} mm` : '', proportion ? `${formatPmtReportNumber(proportion)} %` : ''].filter(Boolean).join(' · ')
    }],
  ]
  return definitions.flatMap(([key, label, requirement]) => {
    const item = source[key]
    if (!item || item.actif !== true) return []
    return [{
      key,
      label,
      requirement: requirement(item),
      source: criterionSourceLabel(item.source),
      reference: text(item.reference),
      state: text(evaluation[key]?.etat),
    }]
  })
}

function surfaceSummaries(resume, surfaces) {
  const stored = Array.isArray(resume?.par_surface) ? resume.par_surface : []
  const names = new Map((Array.isArray(surfaces) ? surfaces : []).map((surface) => [
    text(surface?.id),
    text(surface?.identification) || text(surface?.partie_ouvrage),
  ]))
  return stored
    .filter((item) => item && Number(item.mesures) > 0)
    .map((item) => ({
      id: text(item.id),
      libelle: names.get(text(item.id)) || '',
      count: item.mesures ?? '',
      meanMm: item.moyenne ?? '',
      minMm: item.minimum ?? '',
      maxMm: item.maximum ?? '',
      stdevMm: item.ecart_type ?? '',
      state: text(item.criteres?.etat),
    }))
}

export function pmtConclusionLabel(resume) {
  const state = text(resume?.conformite)
  if (!state) return ''
  if (state === 'provisoire') return 'Synthèse provisoire'
  if (state === 'conforme') return 'Conforme'
  if (state === 'non_conforme') return 'Non conforme'
  if (state === 'non_evaluee') return 'Non évaluée'
  if (state === 'non_applicable') return 'Non applicable'
  return ''
}

function laboratoryCode(meta, feuille) {
  const direct = text(feuille?.labo_code) || text(meta?.laboratoire)
  if (direct) return direct.toUpperCase()
  const match = text(feuille?.reference).match(/^\d{4}-([A-Za-z0-9]+)-/)
  return match ? match[1].toUpperCase() : ''
}

function comparableVolume(value) {
  const raw = text(value).replace(/\s/g, '').replace(',', '.')
  if (!raw) return ''
  const number = Number(raw)
  return Number.isFinite(number) ? String(number) : raw
}

export function presentPmtVolumes(rows, commonVolume = '') {
  const shared = comparableVolume(commonVolume)
  const effective = (Array.isArray(rows) ? rows : [])
    .map((row) => comparableVolume(row?.volume) || shared)
    .filter(Boolean)
  const unique = [...new Set(effective)]
  const identical = unique.length <= 1
  return {
    showInTable: !identical,
    headerVolume: identical ? (unique[0] || shared) : '',
  }
}

export function pmtPreparationNoticeVisible({ prepared = false, conformity = '', status = '' } = {}) {
  if (!prepared) return false
  const normalized = text(status)
  if (normalized === 'Validé technique' || normalized === 'Émis') return false
  const state = text(conformity)
  return state === '' || state === 'non_evaluee'
}

export function pmtControlledSurface(payload) {
  const surfaces = Array.isArray(payload?.preparation?.surfaces) ? payload.preparation.surfaces : []
  const names = surfaces.map((surface) => (
    text(surface?.identification) || text(surface?.partie_ouvrage) || text(surface?.libelle) || text(surface?.nom)
  )).filter(Boolean)
  if (names.length) return [...new Set(names)].join(', ')
  const meta = payload?.meta && typeof payload.meta === 'object' ? payload.meta : {}
  return text(meta.section_controlee)
}

function operationalResume(payload) {
  const source = payload && typeof payload === 'object' ? payload : {}
  const rows = Array.isArray(source.points_rows) ? source.points_rows : []
  return summarizePmtRows(rows, source.meta?.criteres, {
    surfaces: source.preparation?.surfaces,
    commonVolume: source.meta?.volume_materiau_mm3,
  })
}

export function presentPmtReport(payload, feuille) {
  const meta = payload?.meta && typeof payload.meta === 'object' ? payload.meta : {}
  const resume = operationalResume(payload)
  const rows = pmtMeasurementRows(payload, feuille).filter(rowHasResult).map((row) => ({
    point: sheetPointLabel(row?.point ?? row?.essayNumber ?? ''),
    profil: row?.profil ?? row?.profileNumber ?? '',
    positionCodes: Array.isArray(row?.position_codes) ? row.position_codes : [],
    surfaceId: text(row?.surface_id),
    diameter: storedDiameter(row),
    depth: storedDepth(row),
    volume: storedVolume(row),
    observation: row?.observation || row?.observations || '',
  }))
  const volumes = presentPmtVolumes(rows, meta.volume_materiau_mm3)
  const affaireNge = text(meta.affaire_nge_raw) || text(meta.affaire_nge) || text(feuille?.affaire_reference) || text(feuille?.affaire_ref)
  const operators = operatorNames(meta, payload, feuille)
  return {
    affaireNumber: affaireNge,
    affaireNge: text(meta.affaire_nge_raw) || text(meta.affaire_nge) || text(feuille?.affaire_nge),
    affaireRst: text(meta.affaire_rst) || text(feuille?.affaire_reference) || text(feuille?.affaire_ref),
    demande: text(feuille?.demande_reference) || text(feuille?.demande_ref) || text(payload?.demande_reference) || text(payload?.preparation?.demande_reference),
    editionDate: text(payload?.date_redaction) || text(meta.date_redaction) || text(feuille?.date_redaction),
    chantier: text(feuille?.chantier) || text(feuille?.affaire_chantier) || text(meta.reference_chantier),
    siteTitle: text(feuille?.chantier) || text(feuille?.affaire_chantier) || text(meta.reference_chantier),
    laboCode: laboratoryCode(meta, feuille),
    general: {
      operator: operators,
      operators,
      testDate: formatFrenchPeriod(meta.date_essai || meta.date_debut_reelle, meta.date_fin_reelle, meta.heure_debut_reelle, meta.heure_fin_reelle),
      layer: text(meta.couche),
      implementationDate: formatFrenchDate(meta.date_mise_en_oeuvre),
      controlledProduct: text(meta.produit_controle),
      formulaNumber: text(meta.numero_formule),
      layerThickness: text(meta.epaisseur_couche_cm),
      manufacturingLocation: fabricationDesignation(meta),
      controlledSection: text(meta.section_controlee),
      weatherConditions: text(meta.conditions_meteo),
      implementationWorkshop: text(meta.atelier_mise_en_oeuvre),
    },
    constats: text(meta.description_visuelle)
      ? [{ libelle: '', description: text(meta.description_visuelle), etatApparent: '', anomalies: '' }]
      : storedPmtConstats(payload).map((item) => ({
        libelle: item.libelle,
        description: combinedVisualDescription(item.constat) || item.constat.description || '',
        etatApparent: '',
        anomalies: '',
      })),
    criteria: {
      source: criterionSourceLabel(meta.criteria_source) || activeCriteria(meta, resume).map((item) => item.source).filter(Boolean).filter((item, index, list) => list.indexOf(item) === index).join(' · '),
      definition: text(meta.criteria_definition),
      minPmt: meta.criteria_pmt_min ?? '',
      standard: text(meta.norme),
      active: activeCriteria(meta, resume),
    },
    surfaceSummaries: surfaceSummaries(resume, payload?.preparation?.surfaces),
    conclusionLabel: pmtConclusionLabel(resume),
    complement: text(meta.conclusion_courte),
    comments: text(meta.commentaires),
    reference: text(feuille?.reference),
    controlledSurface: pmtControlledSurface(payload),
    provisional: text(resume?.conformite) === 'provisoire' || text(resume?.portee) === 'provisoire',
    rows,
    volumeMm3: volumes.headerVolume,
    showPointVolumes: volumes.showInTable,
    historical: historicalStatistics(meta),
    documentSignatures: payload?.document_signatures && typeof payload.document_signatures === 'object' ? payload.document_signatures : null,
    realizationNorm: realizationNormLabel(feuille?.normative_references),
    storedSummary: {
      count: resume.points ?? '',
      meanMm: resume.profondeur_macrotexture_generale_mm ?? '',
      conformityPercent: resume.evaluation?.individuel?.proportion ?? resume.pourcentage_valeurs_conformes ?? '',
      conformityCount: resume.evaluation?.individuel?.atteints ?? '',
      minMm: resume.min_pmt_mm ?? '',
      maxMm: resume.max_pmt_mm ?? '',
      stdevMm: resume.ecart_type_mm ?? '',
    },
  }
}

export function pmtConclusion(payload, feuille) {
  const meta = payload?.meta && typeof payload.meta === 'object' ? payload.meta : {}
  const resume = operationalResume(payload)
  const official = pmtConclusionLabel(resume)
  const observations = text(feuille?.observations) || text(payload?.observations) || text(meta.commentaires)
  return {
    controlLabel: 'Contrôle',
    conformityLabel: official,
    complement: text(meta.conclusion_courte),
    name: text(meta.signataire_nom),
    functionName: text(meta.signataire_fonction),
    comments: [observations, text(meta.commentaires)].filter(Boolean).filter((item, index, list) => list.indexOf(item) === index).join('\n'),
    provisional: text(resume.conformite) === 'provisoire' || text(resume.portee) === 'provisoire',
  }
}

export function paginatePmtRows(rows, size = ROWS_PER_PAGE) {
  if (!Array.isArray(rows) || rows.length === 0) {
    return [{ rows: [], showStatistics: true }]
  }
  const pages = []
  for (let index = 0; index < rows.length; index += size) {
    pages.push({ rows: rows.slice(index, index + size), showStatistics: false })
  }
  pages[pages.length - 1].showStatistics = true
  return pages
}

export function depthBelowStoredCriterion(depth, minimum) {
  if (depth == null || depth === '' || minimum == null || minimum === '') return false
  const depthValue = Number(String(depth).replace(',', '.'))
  const minimumValue = Number(String(minimum).replace(',', '.'))
  if (!Number.isFinite(depthValue) || !Number.isFinite(minimumValue)) return false
  return depthValue < minimumValue
}
