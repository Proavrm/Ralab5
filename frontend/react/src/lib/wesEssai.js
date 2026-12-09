import { num, rnd } from '@/components/essais/essaiFormUi'
import {
  PORTANCE_CALCUL_VERSION,
  PORTANCE_FAMILY,
  PORTANCE_METHODS,
  descriptiveSummary,
} from '@/lib/portanceFamily'

/** Aucune formule physique Westergaard n’est implémentée. Le domaine de mesure n’est pas codé. */
export const WES_ENGINE = {
  id: 'wes-westergaard-1',
  norme: 'NF P 94-117-3',
  formuleKw: 'non_implementee',
  domaineMesure: null,
  uniteReference: 'MPa/m',
}

/** Facteurs exacts vers MPa/m. 1 MPa/m = 1 MN/m³ = 1 000 kN/m³ = 0,001 N/mm³. */
export const WES_KW_UNITS = {
  'MPa/m': { numerator: 1, denominator: 1, label: 'MPa/m' },
  'MN/m3': { numerator: 1, denominator: 1, label: 'MN/m³' },
  'kN/m3': { numerator: 1, denominator: 1000, label: 'kN/m³' },
  'N/mm3': { numerator: 1000, denominator: 1, label: 'N/mm³' },
}

const UNIT_ALIASES = {
  'mpa/m': 'MPa/m',
  'mn/m3': 'MN/m3',
  'mn/m³': 'MN/m3',
  'kn/m3': 'kN/m3',
  'kn/m³': 'kN/m3',
  'n/mm3': 'N/mm3',
  'n/mm³': 'N/mm3',
}

export const WES_VALIDITE_LABELS = {
  mesures_incompletes: 'Mesures incomplètes',
  validite_non_verifiee: 'Validité non vérifiée',
  essai_valide: 'Essai valide',
  essai_non_valide: 'Essai non valide',
  hors_domaine: 'Hors domaine de mesure',
}

export const WES_CONFORMITE_LABELS = {
  conforme: 'Conforme',
  non_conforme: 'Non conforme',
  non_evaluee: 'Non évaluée',
}

const MODE_RESULTS = 'resultats_mesures'
const MODE_RAW = 'mesures_brutes'

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

export function canonicalKwUnit(unit) {
  const token = text(unit).toLowerCase()
  return UNIT_ALIASES[token] || null
}

export function expressKw(value, unit) {
  const parsed = num(value)
  const known = WES_KW_UNITS[canonicalKwUnit(unit)]
  if (parsed == null || !known) return null
  return (parsed * known.numerator) / known.denominator
}

export function restoreKw(reference, unit) {
  const parsed = num(reference)
  const known = WES_KW_UNITS[canonicalKwUnit(unit)]
  if (parsed == null || !known) return null
  return (parsed * known.denominator) / known.numerator
}

function isRetained(value) {
  const token = text(value).toLowerCase()
  return value === true || value === 1 || token === '1' || token === 'oui' || token === 'true'
}

function exploitableKw(value) {
  const parsed = num(value)
  if (parsed == null || parsed < 0) return null
  return parsed
}

function objectiveOf(row, sheetCriterion) {
  if (text(row?.zone_objectif)) return num(row.zone_objectif)
  return num(sheetCriterion)
}

export function emptyWesSequence(index = 0) {
  return {
    id: index + 1,
    sequence_no: String(index + 1),
    retenue: false,
    justification_non_retenue: '',
    charge: '',
    charge_unite: '',
    pression: '',
    pression_unite: '',
    lecture: '',
    lecture_unite: '',
    coefficient_instrument: '',
    enfoncement: '',
    enfoncement_unite: '',
    enfoncement_utilise: null,
    enfoncement_utilise_unite: '',
    enfoncement_conflit: false,
    duree_s: '',
    valeur_originale: '',
    unite_originale: '',
    observation: '',
    ecart: '',
  }
}

export function emptyWesPoint(index = 0) {
  return {
    id: index + 1,
    point_no: String(index + 1),
    localisation: '',
    valeur_originale: '',
    unite_originale: '',
    kw_mpa_m: '',
    provenance_kw: '',
    validite: '',
    conformite: '',
    selection_resultat: '',
    donnees_manquantes: [],
    diametre_mm: '',
    caracteristiques_plaque: '',
    dispositif_chargement: '',
    dispositif_mesure: '',
    parametres_instrumentaux: '',
    sequences: [],
    observation: '',
  }
}

export function emptyWesPayload() {
  const method = PORTANCE_METHODS.WES
  return {
    famille: PORTANCE_FAMILY,
    calcul_version: PORTANCE_CALCUL_VERSION,
    moteur_wes: WES_ENGINE.id,
    formule_kw: WES_ENGINE.formuleKw,
    grandeur: method.grandeur,
    unite: method.unit,
    unite_reference: WES_ENGINE.uniteReference,
    norme: method.norme,
    mode_acquisition: MODE_RESULTS,
    operateur: '',
    date_essai: '',
    materiel: '',
    equipment_id: null,
    equipment_code: '',
    equipment_snapshot: null,
    partie_ouvrage: '',
    nature_materiau: '',
    source_criteres: '',
    critere_kw_min: '',
    conditions_meteo: '',
    section_controlee: '',
    lieu_production: '',
    ftp_identifiant: '',
    ftp_version: '',
    ftp_designation: '',
    produit_controle: '',
    formulation_produit: '',
    granularite: '',
    couche: '',
    epaisseur_prevue: '',
    epaisseur_reelle: '',
    date_mise_en_oeuvre: '',
    conclusion_courte: '',
    points: [],
    moyenne_kw: null,
    valeur_min: null,
    valeur_max: null,
    taux_conformes_percent: null,
    validite: '',
    conformite_contractuelle: '',
    parametres_utilises: null,
    conclusion: '',
  }
}

function keepOriginal(value) {
  if (value == null) return ''
  return typeof value === 'string' ? value : String(value)
}

function enteredResult(originalValue, originalUnit, legacyReference) {
  const hasOriginal = text(originalValue) !== '' || text(originalUnit) !== ''
  if (hasOriginal) {
    const unit = canonicalKwUnit(originalUnit)
    const parsed = num(originalValue)
    if (!unit || parsed == null) {
      return {
        valeur_originale: keepOriginal(originalValue),
        unite_originale: text(originalUnit),
        kw_mpa_m: '',
        provenance_kw: '',
        convertible: false,
      }
    }
    return {
      valeur_originale: keepOriginal(originalValue),
      unite_originale: unit,
      kw_mpa_m: expressKw(parsed, unit),
      provenance_kw: 'saisi',
      convertible: true,
    }
  }
  const parsed = num(legacyReference)
  if (parsed == null) {
    return {
      valeur_originale: keepOriginal(legacyReference),
      unite_originale: '',
      kw_mpa_m: text(legacyReference) ? keepOriginal(legacyReference) : '',
      provenance_kw: '',
      convertible: false,
    }
  }
  return {
    valeur_originale: keepOriginal(legacyReference),
    unite_originale: WES_ENGINE.uniteReference,
    kw_mpa_m: parsed,
    provenance_kw: 'saisi',
    convertible: true,
  }
}

function normalizeSequence(raw, index) {
  const source = raw && typeof raw === 'object' ? raw : {}
  return {
    ...emptyWesSequence(index),
    ...source,
    id: source.id ?? index + 1,
    sequence_no: text(source.sequence_no) || String(index + 1),
    retenue: isRetained(source.retenue),
    justification_non_retenue: text(source.justification_non_retenue),
    charge: keepOriginal(source.charge),
    charge_unite: text(source.charge_unite),
    pression: keepOriginal(source.pression),
    pression_unite: text(source.pression_unite),
    lecture: keepOriginal(source.lecture),
    lecture_unite: text(source.lecture_unite),
    coefficient_instrument: source.coefficient_instrument ?? '',
    enfoncement: keepOriginal(source.enfoncement),
    enfoncement_unite: text(source.enfoncement_unite),
    duree_s: keepOriginal(source.duree_s),
    valeur_originale: source.valeur_originale ?? '',
    unite_originale: text(source.unite_originale),
    observation: text(source.observation),
    ecart: text(source.ecart),
  }
}

function settlementUsed(sequence) {
  const direct = num(sequence.enfoncement)
  const reading = num(sequence.lecture)
  const factor = num(sequence.coefficient_instrument)
  const fromReading = reading != null && factor != null ? reading * factor : null
  const directUnit = text(sequence.enfoncement_unite)
  const readingUnit = text(sequence.lecture_unite)
  if (direct != null && fromReading != null) {
    if (!directUnit || directUnit !== readingUnit || direct !== fromReading) {
      return { value: null, unit: '', conflict: true }
    }
    return { value: direct, unit: directUnit, conflict: false }
  }
  if (direct != null) return { value: direct, unit: directUnit, conflict: false }
  if (fromReading != null) return { value: fromReading, unit: readingUnit, conflict: false }
  return { value: null, unit: '', conflict: false }
}

function withSettlement(sequence) {
  const settlement = settlementUsed(sequence)
  return {
    ...sequence,
    lecture: keepOriginal(sequence.lecture),
    enfoncement: keepOriginal(sequence.enfoncement),
    coefficient_instrument: sequence.coefficient_instrument ?? '',
    enfoncement_utilise: settlement.value,
    enfoncement_utilise_unite: settlement.unit,
    enfoncement_conflit: settlement.conflict,
  }
}

function normalizePoint(row, index) {
  const source = row && typeof row === 'object' ? row : {}
  const pointNo = text(source.point_no || source.point || source.essai_no || '') || String(index + 1)
  return {
    ...emptyWesPoint(index),
    ...source,
    id: source.id ?? index + 1,
    point_no: pointNo,
    localisation: text(source.localisation),
    valeur_originale: source.valeur_originale ?? '',
    unite_originale: text(source.unite_originale),
    kw_mpa_m: source.kw_mpa_m ?? '',
    observation: text(source.observation || source.observations),
    diametre_mm: source.diametre_mm ?? '',
    caracteristiques_plaque: text(source.caracteristiques_plaque),
    dispositif_chargement: text(source.dispositif_chargement),
    dispositif_mesure: text(source.dispositif_mesure),
    parametres_instrumentaux: source.parametres_instrumentaux ?? '',
    sequences: Array.isArray(source.sequences)
      ? source.sequences.map((item, sequenceIndex) => normalizeSequence(item, sequenceIndex))
      : [],
  }
}

export function unwrapWesPayload(raw) {
  const source = raw && typeof raw === 'object' ? raw : {}
  const points = Array.isArray(source.points) && source.points.length
    ? source.points.map((row, index) => normalizePoint(row, index))
    : emptyWesPayload().points
  const mode = text(source.mode_acquisition) === MODE_RAW ? MODE_RAW : MODE_RESULTS
  return {
    ...emptyWesPayload(),
    ...source,
    mode_acquisition: mode,
    critere_kw_min: source.critere_kw_min ?? '',
    moyenne_kw: source.moyenne_kw ?? null,
    source_criteres: source.source_criteres ?? '',
    points,
  }
}

function pointAttempted(row) {
  if (
    text(row.kw_mpa_m)
    || text(row.valeur_originale)
    || text(row.unite_originale)
    || text(row.observation)
    || text(row.diametre_mm)
    || text(row.caracteristiques_plaque)
    || text(row.dispositif_chargement)
    || text(row.dispositif_mesure)
    || text(row.parametres_instrumentaux)
  ) return true
  return (row.sequences || []).some((item) => (
    item.retenue
    || text(item.valeur_originale)
    || text(item.lecture)
    || text(item.enfoncement)
    || text(item.charge)
    || text(item.pression)
    || text(item.coefficient_instrument)
    || text(item.ecart)
    || text(item.observation)
    || text(item.justification_non_retenue)
  ))
}

function evaluateResultsPoint(row) {
  if (!pointAttempted(row)) {
    return { ...row, provenance_kw: '', validite: '', selection_resultat: '', donnees_manquantes: [] }
  }
  const entered = enteredResult(row.valeur_originale, row.unite_originale, row.kw_mpa_m)
  const parsed = num(entered.kw_mpa_m)
  return {
    ...row,
    ...entered,
    validite: parsed == null ? 'mesures_incompletes' : 'validite_non_verifiee',
    selection_resultat: 'saisi',
  }
}

function evaluateRawPoint(row) {
  const sequences = (row.sequences || []).map((item) => withSettlement(item))
  if (!pointAttempted(row)) {
    return {
      ...row,
      kw_mpa_m: '',
      valeur_originale: '',
      unite_originale: '',
      provenance_kw: '',
      validite: '',
      selection_resultat: '',
      donnees_manquantes: [],
      sequences,
    }
  }
  const retained = sequences.filter((item) => item.retenue)
  let result = {
    valeur_originale: '',
    unite_originale: '',
    kw_mpa_m: '',
    provenance_kw: '',
    convertible: false,
  }
  let selection = 'aucune_retenue'
  let validite = 'validite_non_verifiee'
  if (retained.length === 1) {
    const chosen = retained[0]
    result = enteredResult(chosen.valeur_originale, chosen.unite_originale, '')
    if (num(result.kw_mpa_m) != null) {
      selection = 'sequence_retenue'
      validite = text(chosen.ecart) ? 'essai_non_valide' : 'validite_non_verifiee'
    } else if (text(chosen.lecture) || text(chosen.enfoncement) || text(chosen.charge) || text(chosen.pression) || text(chosen.valeur_originale)) {
      selection = 'mesures_sans_kw'
      validite = 'mesures_incompletes'
    } else {
      selection = 'retenue_sans_mesure'
      validite = 'mesures_incompletes'
    }
  } else if (retained.length > 1) {
    selection = 'plusieurs_retenues'
    validite = retained.some((item) => text(item.ecart)) ? 'essai_non_valide' : 'validite_non_verifiee'
  }
  return {
    ...row,
    ...result,
    validite,
    selection_resultat: selection,
    sequences,
  }
}

function missingData(row, draft) {
  if (!row.validite) return []
  const missing = []
  if (draft.mode_acquisition === MODE_RAW) {
    if (row.selection_resultat === 'plusieurs_retenues') missing.push('Une seule séquence retenue')
    if (row.selection_resultat === 'aucune_retenue') missing.push('Séquence retenue')
    if (row.selection_resultat === 'mesures_sans_kw' || row.selection_resultat === 'retenue_sans_mesure') {
      missing.push('Kw : formule Westergaard non implémentée')
    }
    const unresolved = (row.sequences || []).some((item) => text(item.lecture) && num(item.coefficient_instrument) == null && !text(item.enfoncement))
    if (unresolved) missing.push('Enfoncement distinct de la lecture')
    return missing
  }
  if (exploitableKw(row.kw_mpa_m) == null) missing.push('Kw exploitable')
  if (!text(row.unite_originale)) missing.push('Unité originale')
  if (!text(draft.materiel) && !draft.equipment_id) missing.push('Équipement utilisé')
  if (!text(draft.operateur)) missing.push('Opérateur')
  if (!text(draft.date_essai)) missing.push('Date de réalisation')
  return missing
}

function gatedCriterion(draft, id, raw) {
  const flags = draft?.criteres_activation
  if (flags && Object.prototype.hasOwnProperty.call(flags, id) && flags[id] === false) return null
  return num(raw)
}

function contractualStatus(row, sheetCriterion) {
  const kw = exploitableKw(row.kw_mpa_m)
  const objective = objectiveOf(row, sheetCriterion)
  if (kw == null || objective == null) return 'non_evaluee'
  return kw >= objective ? 'conforme' : 'non_conforme'
}

function rollupValidity(points) {
  const statuses = points.map((row) => row.validite).filter(Boolean)
  if (!statuses.length) return 'mesures_incompletes'
  if (statuses.includes('hors_domaine')) return 'hors_domaine'
  if (statuses.includes('essai_non_valide')) return 'essai_non_valide'
  if (statuses.includes('mesures_incompletes')) return 'mesures_incompletes'
  if (statuses.includes('validite_non_verifiee')) return 'validite_non_verifiee'
  return 'essai_valide'
}

function rollupConformity(points) {
  const statuses = points.map((row) => row.conformite).filter((value) => value && value !== 'non_evaluee')
  if (!statuses.length) return 'non_evaluee'
  if (statuses.includes('non_conforme')) return 'non_conforme'
  return 'conforme'
}

function parametersUsed(draft) {
  return {
    mode_acquisition: draft.mode_acquisition,
    formule_kw: WES_ENGINE.formuleKw,
    domaine_mesure: WES_ENGINE.domaineMesure,
    unite_reference: WES_ENGINE.uniteReference,
    coefficients_appliques_au_kw: false,
    formules_plaque_statique_appliquees: false,
    equipement_utilise_id: draft.equipment_id ?? null,
    equipement_prevu: draft.equipement_prevu || draft.preparation?.equipement_prevu || null,
  }
}

export function computeWesResultats(raw) {
  const draft = unwrapWesPayload(raw)
  const rawMode = draft.mode_acquisition === MODE_RAW
  const sheetCriterion = gatedCriterion(draft, 'kw', draft.critere_kw_min)
  const points = draft.points.map((row) => {
    const evaluated = rawMode ? evaluateRawPoint(row) : evaluateResultsPoint(row)
    return {
      ...evaluated,
      donnees_manquantes: missingData(evaluated, draft),
      conformite: contractualStatus(evaluated, sheetCriterion),
    }
  })
  const values = points.map((row) => exploitableKw(row.kw_mpa_m)).filter((value) => value != null)
  const summary = descriptiveSummary(values, 1)
  const judged = points.filter((row) => exploitableKw(row.kw_mpa_m) != null && objectiveOf(row, sheetCriterion) != null)
  const taux = judged.length
    ? rnd((judged.filter((row) => row.conformite === 'conforme').length / judged.length) * 100, 0)
    : null
  return {
    ...draft,
    moteur_wes: WES_ENGINE.id,
    formule_kw: WES_ENGINE.formuleKw,
    unite_reference: WES_ENGINE.uniteReference,
    parametres_utilises: parametersUsed(draft),
    points,
    moyenne_kw: summary.mean,
    valeur_min: summary.min,
    valeur_max: summary.max,
    taux_conformes_percent: taux,
    validite: rollupValidity(points),
    conformite_contractuelle: rollupConformity(points),
    nb_points: values.length,
  }
}

export function serializeWesPayload(raw) {
  const computed = computeWesResultats(raw)
  const method = PORTANCE_METHODS.WES
  return {
    ...computed,
    famille: PORTANCE_FAMILY,
    calcul_version: PORTANCE_CALCUL_VERSION,
    moteur_wes: WES_ENGINE.id,
    formule_kw: WES_ENGINE.formuleKw,
    grandeur: method.grandeur,
    unite: method.unit,
    unite_reference: WES_ENGINE.uniteReference,
    norme: method.norme,
    points: computed.points.map((row, index) => ({
      ...row,
      point_no: text(row.point_no) || String(index + 1),
      point: text(row.point_no) || String(index + 1),
      kw_mpa_m: num(row.kw_mpa_m) ?? row.kw_mpa_m,
      observation: text(row.observation),
    })),
  }
}
