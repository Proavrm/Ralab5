/**
 * Moteur unique PMT, NF EN 13036-1:2010 §6.
 * PMT = 4 × V / (π × Dm²), sans arrondi intermédiaire.
 * Le frontend importe ce module. Les tests l'exécutent tel quel.
 * Aucune seconde formule n'est maintenue côté serveur.
 */

export const PMT_ENGINE = {
  id: 'pmt-macrotexture-1',
  version: '1',
  standard: 'NF EN 13036-1:2010',
  paragraph: '6',
  formula: 'PMT = 4 × V / (π × Dm²)',
  volumeUnit: 'mm3',
  diameterUnit: 'mm',
  resultUnit: 'mm',
  minimumIndividualDiameters: 4,
}

export const PMT_ACQUISITION = {
  DIAMETERS: 'diametres_individuels',
  MEAN: 'diametre_moyen',
  DIRECT: 'pmt_directe',
  HISTORICAL: 'historique_importe',
}

const ACQUISITION_IDS = new Set(Object.values(PMT_ACQUISITION))

export function parsePmtNumber(value) {
  if (value == null) return null
  if (typeof value === 'number') return Number.isFinite(value) ? value : null
  const text = String(value).replace(/[\s\u00a0\u202f]/g, '').replace(',', '.')
  if (!text || text === '.' || text === '-' || text === '+') return null
  const parsed = Number(text)
  return Number.isFinite(parsed) ? parsed : null
}

export function pmtFromVolumeAndMean(volumeMm3, diameterMm) {
  const volume = parsePmtNumber(volumeMm3)
  const diameter = parsePmtNumber(diameterMm)
  if (volume == null) return { pmt: null, reason: 'volume_absent' }
  if (volume === 0) return { pmt: null, reason: 'volume_nul' }
  if (volume < 0) return { pmt: null, reason: 'volume_negatif' }
  if (diameter == null) return { pmt: null, reason: 'diametre_absent' }
  if (diameter === 0) return { pmt: null, reason: 'diametre_nul' }
  if (diameter < 0) return { pmt: null, reason: 'diametre_negatif' }
  return { pmt: (4 * volume) / (Math.PI * diameter * diameter), reason: '' }
}

function enteredNumbers(values) {
  const entered = []
  for (const value of Array.isArray(values) ? values : []) {
    if (value == null || String(value).trim() === '') continue
    const parsed = parsePmtNumber(value)
    entered.push(parsed)
  }
  return entered
}

export function individualDiameterSeries(values) {
  const entered = enteredNumbers(values)
  if (!entered.length) {
    return { count: 0, mean: null, complete: false, reason: 'diametre_absent' }
  }
  if (entered.some((value) => value == null)) {
    return { count: entered.length, mean: null, complete: false, reason: 'diametre_non_fini' }
  }
  if (entered.some((value) => value === 0)) {
    return { count: entered.length, mean: null, complete: false, reason: 'diametre_nul' }
  }
  if (entered.some((value) => value < 0)) {
    return { count: entered.length, mean: null, complete: false, reason: 'diametre_negatif' }
  }
  const mean = entered.reduce((sum, value) => sum + value, 0) / entered.length
  const complete = entered.length >= PMT_ENGINE.minimumIndividualDiameters
  return {
    count: entered.length,
    mean,
    complete,
    reason: complete ? '' : 'serie_incomplete',
  }
}

export function inferPmtAcquisition(row) {
  const source = row && typeof row === 'object' ? row : {}
  const explicit = String(source.acquisition || '').trim()
  if (ACQUISITION_IDS.has(explicit)) return explicit
  const stamped = String(source.moteur || '') === PMT_ENGINE.id || Boolean(String(source.provenance_pmt || '').trim())
  const stored = parsePmtNumber(source.profondeur_macrotexture_mm ?? source.pmt_mm)
  if (stored != null && !stamped) return PMT_ACQUISITION.HISTORICAL
  return ''
}

function volumeForCalculation(row, commonVolume) {
  const specific = parsePmtNumber(row?.volume_specifique_mm3)
  if (String(row?.volume_specifique_mm3 ?? '').trim() !== '') {
    return { value: specific, source: 'specifique', raw: row.volume_specifique_mm3 }
  }
  if (String(row?.provenance_pmt || '') === 'calcule_ralab' && String(row?.volume_utilise_mm3 ?? '').trim() !== '') {
    return { value: parsePmtNumber(row.volume_utilise_mm3), source: 'utilise', raw: row.volume_utilise_mm3 }
  }
  if (String(commonVolume ?? '').trim() === '') return { value: null, source: 'absent', raw: '' }
  return { value: parsePmtNumber(commonVolume), source: 'commun', raw: commonVolume }
}

export function evaluatePmtPoint(row, commonVolume) {
  const source = row && typeof row === 'object' ? row : {}
  const mode = inferPmtAcquisition(source)
  const base = {
    mode,
    provenance_pmt: '',
    pmt: null,
    diametre_moyen: null,
    volume: null,
    volumeSource: '',
    exploitable: false,
    calculable: false,
    validite_technique: 'non_verifiee',
    renseigne: false,
    historique: mode === PMT_ACQUISITION.HISTORICAL,
    reason: mode ? '' : 'prevu',
    moteur: '',
    moteur_version: '',
  }
  if (mode === PMT_ACQUISITION.HISTORICAL) {
    const stored = parsePmtNumber(source.profondeur_macrotexture_mm ?? source.pmt_mm)
    return {
      ...base,
      provenance_pmt: 'importe',
      pmt: stored,
      diametre_moyen: parsePmtNumber(source.diametre_moyen_tache_mm),
      exploitable: stored != null && stored >= 0,
      calculable: false,
      renseigne: stored != null,
      reason: 'historique',
    }
  }
  if (mode === PMT_ACQUISITION.DIRECT) {
    const entered = parsePmtNumber(source.pmt_saisie_mm ?? source.profondeur_macrotexture_mm)
    const typed = String(source.pmt_saisie_mm ?? '').trim() !== '' || String(source.provenance_pmt || '') === 'saisi'
    return {
      ...base,
      provenance_pmt: typed && entered != null ? 'saisi' : '',
      pmt: typed ? entered : null,
      exploitable: typed && entered != null && entered >= 0,
      calculable: false,
      renseigne: typed,
      reason: typed ? 'saisi' : 'pmt_absente',
    }
  }
  if (mode !== PMT_ACQUISITION.DIAMETERS && mode !== PMT_ACQUISITION.MEAN) return base

  const volume = volumeForCalculation(source, commonVolume)
  let diameter = null
  let reason = ''
  if (mode === PMT_ACQUISITION.DIAMETERS) {
    const series = individualDiameterSeries(source.diametres_mm)
    diameter = series.complete ? series.mean : null
    reason = series.reason
    base.diametre_moyen = series.mean
    base.renseigne = series.count > 0
    if (!series.complete) {
      return { ...base, volume: volume.value, volumeSource: volume.source, calculable: false, reason: series.reason || 'serie_incomplete' }
    }
  } else {
    const raw = String(source.diametre_moyen_saisi_mm ?? '').trim() !== ''
      ? source.diametre_moyen_saisi_mm
      : ''
    diameter = parsePmtNumber(raw)
    base.renseigne = raw !== ''
    if (raw === '') reason = 'diametre_absent'
  }
  const calculated = pmtFromVolumeAndMean(volume.raw, diameter)
  const produced = calculated.pmt != null
  const admissible = produced && calculated.pmt >= 0
  return {
    ...base,
    provenance_pmt: admissible ? 'calcule_ralab' : '',
    pmt: calculated.pmt,
    diametre_moyen: diameter,
    volume: volume.value,
    volumeSource: volume.source,
    exploitable: admissible,
    calculable: produced,
    renseigne: base.renseigne || produced,
    reason: admissible ? '' : (calculated.reason || reason),
    moteur: admissible ? PMT_ENGINE.id : '',
    moteur_version: admissible ? PMT_ENGINE.version : '',
  }
}

function exact(value) {
  return value == null ? '' : String(value)
}

export function integratePmtPoint(row, commonVolume) {
  const source = row && typeof row === 'object' ? { ...row } : {}
  const previous = inferPmtAcquisition(source)
  if (previous === PMT_ACQUISITION.HISTORICAL && !ACQUISITION_IDS.has(String(source.acquisition || '').trim())) {
    return source
  }
  if (
    previous === PMT_ACQUISITION.HISTORICAL
    && source.acquisition
    && source.acquisition !== PMT_ACQUISITION.HISTORICAL
    && String(source.pmt_historique_mm ?? '').trim() === ''
  ) {
    source.pmt_historique_mm = source.profondeur_macrotexture_mm ?? source.pmt_mm ?? ''
  }
  const evaluated = evaluatePmtPoint(source, commonVolume)
  if (evaluated.mode === PMT_ACQUISITION.HISTORICAL) {
    source.acquisition = PMT_ACQUISITION.HISTORICAL
    source.provenance_pmt = 'importe'
    source.profondeur_macrotexture_mm = source.pmt_historique_mm || source.profondeur_macrotexture_mm || ''
    source.moteur = ''
    source.moteur_version = ''
    return source
  }
  if (evaluated.mode === PMT_ACQUISITION.DIRECT) {
    source.provenance_pmt = evaluated.exploitable ? 'saisi' : ''
    source.profondeur_macrotexture_mm = evaluated.exploitable ? exact(source.pmt_saisie_mm) : ''
    source.moteur = ''
    source.moteur_version = ''
    return source
  }
  if (evaluated.mode === PMT_ACQUISITION.DIAMETERS || evaluated.mode === PMT_ACQUISITION.MEAN) {
    if (evaluated.mode === PMT_ACQUISITION.DIAMETERS) {
      source.diametre_moyen_calcule_mm = evaluated.diametre_moyen != null ? exact(evaluated.diametre_moyen) : ''
    }
    if (evaluated.exploitable) {
      const alreadyCalculated = source.provenance_pmt === 'calcule_ralab'
      const currentMean = String(source.diametre_moyen_tache_mm ?? '').trim()
      source.profondeur_macrotexture_mm = exact(evaluated.pmt)
      source.pmt_calculee_mm = exact(evaluated.pmt)
      source.provenance_pmt = 'calcule_ralab'
      source.moteur = PMT_ENGINE.id
      source.moteur_version = PMT_ENGINE.version
      source.formule_pmt = PMT_ENGINE.formula
      source.volume_utilise_mm3 = exact(evaluated.volume)
      source.diametre_moyen_utilise_mm = exact(evaluated.diametre_moyen)
      if (!currentMean || alreadyCalculated) source.diametre_moyen_tache_mm = exact(evaluated.diametre_moyen)
    } else if (source.provenance_pmt === 'calcule_ralab') {
      source.profondeur_macrotexture_mm = ''
      source.provenance_pmt = ''
      source.moteur = ''
      source.moteur_version = ''
    }
    return source
  }
  return source
}

function activeFlag(value) {
  if (value === true || value === 1) return true
  const token = String(value ?? '').trim().toLowerCase()
  return token === '1' || token === 'true' || token === 'oui' || token === 'actif'
}

function requirement(source, valueKeys) {
  const incoming = source && typeof source === 'object' ? source : {}
  const item = {
    actif: activeFlag(incoming.actif),
    source: String(incoming.source ?? '').trim(),
    reference: String(incoming.reference ?? '').trim(),
  }
  valueKeys.forEach((key) => {
    item[key] = String(incoming[key] ?? '').trim()
  })
  return item
}

export function officialPmtCriteria(criteres) {
  const source = criteres && typeof criteres === 'object' && !Array.isArray(criteres) ? criteres : {}
  const criteria = {
    individuel: requirement(source.individuel, ['pmt_min_mm']),
    moyenne: requirement(source.moyenne, ['pmt_moyenne_min_mm']),
    statistique: requirement(source.statistique, ['seuil_pmt_mm', 'proportion_min_pct']),
  }
  if (source.nombre_min_mesures && typeof source.nombre_min_mesures === 'object') {
    criteria.nombre_min_mesures = requirement(source.nombre_min_mesures, ['nombre'])
  }
  return criteria
}

export function pmtCriteriaSignals(meta, surfaces) {
  const current = meta && typeof meta === 'object' ? meta : {}
  const official = officialPmtCriteria(current.criteres)
  const legacy = String(current.criteria_pmt_min ?? '').trim()
  const officialMin = official.individuel.pmt_min_mm
  const signals = []
  if (legacy && !officialMin) {
    signals.push({
      code: 'historique_conserve',
      message: `Seuil historique conservé : ${legacy} mm. Il n'est pas évalué et il n'est pas supprimé.`,
    })
  } else if (legacy && officialMin && legacy !== officialMin) {
    signals.push({
      code: 'divergence_seuil',
      message: `Divergence conservée : le seuil historique est ${legacy} mm, le critère officiel est ${officialMin} mm. Aucune des deux valeurs n'est supprimée.`,
    })
  }
  ;(Array.isArray(surfaces) ? surfaces : []).forEach((surface) => {
    const surfaceMin = String(surface?.criteres?.individuel?.pmt_min_mm ?? '').trim()
    if (!surfaceMin || surfaceMin === officialMin) return
    signals.push({
      code: 'divergence_surface',
      message: `La surface ${surface?.id || ''} conserve un seuil ${surfaceMin} mm, distinct de la source officielle. Il n'est pas évalué et il n'est pas supprimé.`,
    })
  })
  return signals
}

function surfaceIdentity(row, surfaces) {
  const list = Array.isArray(surfaces) ? surfaces : []
  const explicit = String(row?.surface_id || '').trim()
  if (explicit) return explicit
  if (list.length <= 1) return list[0]?.id || 'feuille'
  return 'non_affecte'
}

const STD_CONVENTION = 'experimental_n_moins_1'

function descriptive(values) {
  if (!values.length) {
    return { mesures: 0, moyenne: null, minimum: null, maximum: null, ecart_type: null }
  }
  const sum = values.reduce((total, value) => total + value, 0)
  const moyenne = sum / values.length
  let ecart = null
  if (values.length >= 2) {
    const square = values.reduce((total, value) => total + ((value - moyenne) ** 2), 0)
    ecart = Math.sqrt(square / (values.length - 1))
  }
  return {
    mesures: values.length,
    moyenne,
    minimum: Math.min(...values),
    maximum: Math.max(...values),
    ecart_type: ecart,
  }
}

function proportion(count, total) {
  if (!total) return null
  return (count / total) * 100
}

function judged(etat, atteints, total, extra = {}) {
  return { etat, atteints, proportion: proportion(atteints, total), ...extra }
}

function evaluateOnValues(values, criteria) {
  const total = values.length
  const individuel = criteria.individuel
  const moyenne = criteria.moyenne
  const statistique = criteria.statistique
  let individualState = { etat: 'non_applicable', atteints: null, proportion: null }
  if (individuel.actif) {
    const threshold = parsePmtNumber(individuel.pmt_min_mm)
    if (threshold == null || !total) individualState = judged('non_evaluee', null, 0)
    else {
      const atteints = values.filter((value) => value >= threshold).length
      individualState = judged(atteints === total ? 'conforme' : 'non_conforme', atteints, total, { seuil: threshold })
    }
  }
  let meanState = { etat: 'non_applicable', atteints: null, proportion: null }
  if (moyenne.actif) {
    const threshold = parsePmtNumber(moyenne.pmt_moyenne_min_mm)
    const stats = descriptive(values)
    if (threshold == null || stats.moyenne == null) meanState = judged('non_evaluee', null, 0)
    else meanState = judged(stats.moyenne >= threshold ? 'conforme' : 'non_conforme', null, total, { seuil: threshold })
  }
  let proportionState = { etat: 'non_applicable', atteints: null, proportion: null }
  if (statistique.actif) {
    const threshold = parsePmtNumber(statistique.seuil_pmt_mm)
    const minimum = parsePmtNumber(statistique.proportion_min_pct)
    if (threshold == null || minimum == null || !total) proportionState = judged('non_evaluee', null, 0)
    else {
      const atteints = values.filter((value) => value >= threshold).length
      const share = proportion(atteints, total)
      proportionState = judged(share >= minimum ? 'conforme' : 'non_conforme', atteints, total, { seuil: threshold, proportion_min: minimum })
    }
  }
  const states = [individualState, meanState, proportionState]
  if (criteria.nombre_min_mesures) {
    const countRule = criteria.nombre_min_mesures
    let countState = { etat: 'non_applicable', atteints: total, proportion: null }
    if (countRule.actif) {
      const minimum = parsePmtNumber(countRule.nombre)
      if (minimum == null || !total) countState = judged('non_evaluee', total, total)
      else countState = judged(total >= minimum ? 'conforme' : 'non_conforme', total, total, { seuil: minimum })
    }
    states.push(countState)
  }
  return {
    individuel: individualState,
    moyenne: meanState,
    statistique: proportionState,
    nombre_min_mesures: states[3] || null,
    etat: combineStates(states.map((item) => item.etat)),
  }
}

function combineStates(states) {
  const active = states.filter((state) => state && state !== 'non_applicable')
  if (!active.length) return 'non_evaluee'
  if (active.includes('non_conforme')) return 'non_conforme'
  if (active.includes('non_evaluee')) return 'non_evaluee'
  return 'conforme'
}

export function summarizePmtSheet(rows, options = {}) {
  const list = Array.isArray(rows) ? rows : []
  const surfaces = Array.isArray(options.surfaces) ? options.surfaces : []
  const criteria = officialPmtCriteria(options.criteres)
  const evaluated = list.map((row) => ({ row, result: evaluatePmtPoint(row, options.commonVolume) }))
  const groups = new Map()
  for (const item of evaluated) {
    const key = surfaceIdentity(item.row, surfaces)
    if (!groups.has(key)) groups.set(key, { id: key, values: [] })
    if (item.result.exploitable && item.result.pmt != null) groups.get(key).values.push(item.result.pmt)
  }
  const parSurface = [...groups.values()].map((group) => {
    const stats = descriptive(group.values)
    const judgement = evaluateOnValues(group.values, criteria)
    return {
      id: group.id,
      ...stats,
      ecart_type_convention: stats.mesures >= 2 ? STD_CONVENTION : '',
      recommandation_54: stats.mesures > 0 && stats.mesures < 4,
      criteres: judgement,
    }
  })
  const populated = parSurface.filter((group) => group.mesures > 0)
  const separate = populated.length > 1
  const single = populated.length === 1 ? populated[0] : null
  const openRows = evaluated.some((item) => !item.result.exploitable && !item.result.renseigne)
  const criterionKeys = ['individuel', 'moyenne', 'statistique']
  if (criteria.nombre_min_mesures) criterionKeys.push('nombre_min_mesures')
  const evaluation = {}
  criterionKeys.forEach((key) => {
    const source = criteria[key]
    if (!source?.actif) {
      evaluation[key] = { etat: 'non_applicable', atteints: null, proportion: null }
      return
    }
    if (populated.length === 1) {
      evaluation[key] = populated[0].criteres[key]
      return
    }
    if (!populated.length) {
      evaluation[key] = { etat: 'non_evaluee', atteints: null, proportion: null }
      return
    }
    evaluation[key] = {
      etat: combineStates(populated.map((group) => group.criteres[key]?.etat)),
      atteints: null,
      proportion: null,
    }
  })
  const conclusion = populated.length
    ? combineStates(populated.map((group) => group.criteres.etat))
    : 'non_evaluee'
  const definitive = !openRows
  const displayed = !definitive && conclusion === 'conforme' ? 'provisoire' : conclusion
  return {
    moteur: PMT_ENGINE.id,
    moteur_version: PMT_ENGINE.version,
    prevus: list.length,
    renseignes: evaluated.filter((item) => item.result.renseigne).length,
    calculables: evaluated.filter((item) => item.result.calculable).length,
    historiques: evaluated.filter((item) => item.result.historique && item.result.exploitable).length,
    mesures: populated.reduce((total, group) => total + group.mesures, 0),
    moyenne: separate || !single ? null : single.moyenne,
    minimum: separate || !single ? null : single.minimum,
    maximum: separate || !single ? null : single.maximum,
    ecart_type: separate || !single ? null : single.ecart_type,
    ecart_type_convention: !separate && single && single.mesures >= 2 ? STD_CONVENTION : '',
    synthese_unique: !separate,
    par_surface: parSurface,
    conformite: displayed,
    conclusion_criteres: conclusion,
    portee: definitive ? 'definitive' : 'provisoire',
    pourcentage_conformes: null,
    criteres: criteria,
    evaluation,
    evaluations: parSurface.map((group) => ({ id: group.id, criteres: group.criteres })),
    recommandation_54: populated.some((group) => group.recommandation_54),
    critere_renseigne: [criteria.individuel, criteria.moyenne, criteria.statistique, criteria.nombre_min_mesures]
      .some((item) => item?.actif),
  }
}

export function displayedMeanDiameter(row) {
  const mode = inferPmtAcquisition(row)
  if (mode === PMT_ACQUISITION.DIAMETERS) return row?.diametre_moyen_calcule_mm || ''
  if (mode === PMT_ACQUISITION.MEAN) return row?.diametre_moyen_saisi_mm || ''
  return row?.diametre_moyen_tache_mm || ''
}
