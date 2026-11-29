const ROWS_PER_PAGE = 22

function text(value) {
  if (value == null) return ''
  return String(value).trim()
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

function historicalStatistics(meta) {
  const provenance = meta?.provenance?.statistiques_historiques
  const imported = meta?.statistiques_historiques
  const source = provenance && typeof provenance === 'object'
    ? provenance
    : (imported && typeof imported === 'object' ? imported : null)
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

export function presentPmtReport(payload, feuille) {
  const meta = payload?.meta && typeof payload.meta === 'object' ? payload.meta : {}
  const resume = payload?.resume && typeof payload.resume === 'object' ? payload.resume : {}
  const rows = pmtMeasurementRows(payload, feuille).map((row) => ({
    point: row?.point ?? row?.essayNumber ?? '',
    profil: row?.profil ?? row?.profileNumber ?? '',
    positionCodes: Array.isArray(row?.position_codes) ? row.position_codes : [],
    diameter: row?.diametre_moyen_tache_mm ?? row?.diameter ?? '',
    depth: row?.profondeur_macrotexture_mm ?? row?.textureDepth ?? '',
    observation: row?.observation || row?.observations || '',
  }))
  return {
    affaireNumber: text(meta.affaire_nge_raw) || text(meta.affaire_nge) || text(feuille?.affaire_reference) || text(feuille?.affaire_ref),
    editionDate: text(payload?.date_redaction) || text(meta.date_redaction) || text(feuille?.date_redaction),
    siteTitle: text(meta.section_controlee) || text(meta.reference_chantier) || text(payload?.section_controlee) || text(feuille?.affaire_chantier),
    general: {
      operator: text(meta.operateur) || text(payload?.operateur) || text(feuille?.operateur),
      testDate: text(meta.date_essai) || text(payload?.date_essai) || text(feuille?.date_feuille),
      layer: text(meta.couche),
      implementationDate: text(meta.date_mise_en_oeuvre),
      controlledProduct: text(meta.produit_controle),
      formulaNumber: text(meta.numero_formule),
      layerThickness: text(meta.epaisseur_couche_cm),
      manufacturingLocation: text(meta.lieu_fabrication),
      controlledSection: text(meta.section_controlee),
      weatherConditions: text(meta.conditions_meteo),
      implementationWorkshop: text(meta.atelier_mise_en_oeuvre),
    },
    criteria: {
      source: text(meta.criteria_source),
      definition: text(meta.criteria_definition),
      minPmt: meta.criteria_pmt_min ?? '',
      standard: text(meta.norme),
    },
    rows,
    volumeMm3: meta.volume_materiau_mm3 ?? '',
    historical: historicalStatistics(meta),
    storedSummary: {
      count: resume.points ?? '',
      meanMm: resume.profondeur_macrotexture_generale_mm ?? '',
      conformityPercent: resume.pourcentage_valeurs_conformes ?? '',
      minMm: resume.min_pmt_mm ?? '',
      maxMm: resume.max_pmt_mm ?? '',
    },
  }
}

export function pmtConclusion(payload, feuille) {
  const meta = payload?.meta && typeof payload.meta === 'object' ? payload.meta : {}
  return {
    controlLabel: 'Contrôle',
    conformityLabel: text(meta.conclusion_courte),
    name: text(meta.signataire_nom) || text(payload?.operateur) || text(feuille?.operateur),
    functionName: text(meta.signataire_fonction),
    comments: text(meta.commentaires),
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
