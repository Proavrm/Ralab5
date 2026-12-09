import { num, rnd } from '@/components/essais/essaiFormUi'
import {
  PORTANCE_CALCUL_VERSION,
  PORTANCE_FAMILY,
  PORTANCE_METHODS,
  descriptiveSummary,
} from '@/lib/portanceFamily'

/** Aucune formule physique Dynaplaque n’est implémentée. Le domaine de mesure n’est pas codé. */
export const PLD_ENGINE = {
  id: 'pld-dynaplaque-1',
  norme: 'NF P 94-117-2',
  formuleModule: 'non_implementee',
  domaineMesureMpa: null,
}

export const PLD_VALIDITE_LABELS = {
  mesures_incompletes: 'Mesures incomplètes',
  validite_non_verifiee: 'Validité non vérifiée',
  essai_valide: 'Essai valide',
  essai_non_valide: 'Essai non valide',
  hors_domaine: 'Hors domaine de mesure',
}

export const PLD_CONFORMITE_LABELS = {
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

function isRetained(value) {
  const token = text(value).toLowerCase()
  return value === true || value === 1 || token === '1' || token === 'oui' || token === 'true'
}

function exploitableModule(value) {
  const parsed = num(value)
  if (parsed == null || parsed < 0) return null
  return parsed
}

function objectiveOf(row, sheetCriterion) {
  if (text(row?.zone_objectif)) return num(row.zone_objectif)
  return num(sheetCriterion)
}

export function emptyPldMeasure() {
  return { grandeur: '', valeur: '', unite: '' }
}

export function emptyPldSollicitation(index = 0) {
  return {
    id: index + 1,
    sollicitation_no: String(index + 1),
    retenue: false,
    justification_non_retenue: '',
    identification: '',
    dispositif: '',
    parametres_equipement: '',
    parametres_traitement: '',
    coefficients: '',
    module_dyn_mpa: '',
    mesures: [],
    observation: '',
    ecart: '',
  }
}

export function emptyPldPoint(index = 0) {
  return {
    id: index + 1,
    point_no: String(index + 1),
    localisation: '',
    identification_mesure: '',
    module_dyn_mpa: '',
    provenance_module: '',
    validite_indiquee: '',
    validite: '',
    conformite: 'non_evaluee',
    selection_resultat: '',
    donnees_manquantes: [],
    sollicitations: [],
    observation: '',
  }
}

export function emptyPldPayload() {
  const method = PORTANCE_METHODS.PLD
  return {
    famille: PORTANCE_FAMILY,
    calcul_version: PORTANCE_CALCUL_VERSION,
    moteur_pld: PLD_ENGINE.id,
    formule_module: PLD_ENGINE.formuleModule,
    grandeur: method.grandeur,
    unite: method.unit,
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
    diametre_plaque_mm: '',
    source_criteres: '',
    critere_module_dyn_min_mpa: '',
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
    moyenne_module_dyn_mpa: null,
    valeur_min_mpa: null,
    valeur_max_mpa: null,
    taux_conformes_percent: null,
    validite: '',
    conformite_contractuelle: '',
    parametres_utilises: null,
    conclusion: '',
  }
}

function normalizeMeasure(raw) {
  const source = raw && typeof raw === 'object' ? raw : {}
  return {
    ...source,
    grandeur: text(source.grandeur),
    valeur: source.valeur == null ? '' : String(source.valeur),
    unite: source.unite == null ? '' : String(source.unite),
  }
}

function normalizeSollicitation(raw, index) {
  const source = raw && typeof raw === 'object' ? raw : {}
  return {
    ...emptyPldSollicitation(index),
    ...source,
    id: source.id ?? index + 1,
    sollicitation_no: text(source.sollicitation_no) || String(index + 1),
    retenue: isRetained(source.retenue),
    justification_non_retenue: text(source.justification_non_retenue),
    identification: text(source.identification),
    dispositif: text(source.dispositif),
    parametres_equipement: source.parametres_equipement ?? '',
    parametres_traitement: source.parametres_traitement ?? '',
    coefficients: source.coefficients ?? '',
    module_dyn_mpa: source.module_dyn_mpa ?? '',
    mesures: Array.isArray(source.mesures) ? source.mesures.map((item) => normalizeMeasure(item)) : [],
    observation: text(source.observation),
    ecart: text(source.ecart),
  }
}

function normalizePoint(row, index) {
  const source = row && typeof row === 'object' ? row : {}
  const pointNo = text(source.point_no || source.point || source.essai_no || '') || String(index + 1)
  return {
    ...emptyPldPoint(index),
    ...source,
    id: source.id ?? index + 1,
    point_no: pointNo,
    localisation: text(source.localisation),
    identification_mesure: text(source.identification_mesure),
    module_dyn_mpa: source.module_dyn_mpa ?? source.ev2_mpa ?? '',
    validite_indiquee: text(source.validite_indiquee),
    observation: text(source.observation || source.observations),
    sollicitations: Array.isArray(source.sollicitations)
      ? source.sollicitations.map((item, solIndex) => normalizeSollicitation(item, solIndex))
      : [],
  }
}

export function unwrapPldPayload(raw) {
  const source = raw && typeof raw === 'object' ? raw : {}
  const points = Array.isArray(source.points)
    ? source.points.map((row, index) => normalizePoint(row, index))
    : []
  const mode = text(source.mode_acquisition) === MODE_RAW ? MODE_RAW : MODE_RESULTS
  return {
    ...emptyPldPayload(),
    ...source,
    mode_acquisition: mode,
    critere_module_dyn_min_mpa: source.critere_module_dyn_min_mpa ?? source.critere_ev2_min_mpa ?? '',
    moyenne_module_dyn_mpa: source.moyenne_module_dyn_mpa ?? source.moyenne_ev2_mpa ?? null,
    points,
  }
}

function hasMeasure(sollicitation) {
  return (sollicitation.mesures || []).some((item) => text(item.valeur) || text(item.grandeur) || text(item.unite))
}

function pointAttempted(row) {
  if (text(row.module_dyn_mpa) || text(row.identification_mesure) || text(row.observation) || text(row.validite_indiquee)) return true
  return (row.sollicitations || []).some((item) => (
    item.retenue
    || text(item.module_dyn_mpa)
    || text(item.identification)
    || text(item.dispositif)
    || text(item.ecart)
    || text(item.observation)
    || text(item.justification_non_retenue)
    || hasMeasure(item)
  ))
}

function evaluateResultsPoint(row) {
  if (!pointAttempted(row)) {
    return { ...row, provenance_module: '', validite: '', selection_resultat: '', donnees_manquantes: [] }
  }
  const parsed = num(row.module_dyn_mpa)
  return {
    ...row,
    provenance_module: parsed == null ? '' : 'saisi',
    validite: parsed == null ? 'mesures_incompletes' : 'validite_non_verifiee',
    selection_resultat: 'saisi',
  }
}

function evaluateRawPoint(row) {
  const sollicitations = row.sollicitations || []
  if (!pointAttempted(row)) {
    return {
      ...row,
      module_dyn_mpa: '',
      provenance_module: '',
      validite: '',
      selection_resultat: '',
      donnees_manquantes: [],
      sollicitations,
    }
  }
  const retained = sollicitations.filter((item) => item.retenue)
  let module = ''
  let provenance = ''
  let selection = 'aucune_retenue'
  let validite = 'validite_non_verifiee'
  if (retained.length === 1) {
    const chosen = retained[0]
    const parsed = num(chosen.module_dyn_mpa)
    if (parsed != null && parsed >= 0) {
      module = parsed
      provenance = 'saisi'
      selection = 'sollicitation_retenue'
      validite = text(chosen.ecart) ? 'essai_non_valide' : 'validite_non_verifiee'
    } else if (hasMeasure(chosen) || text(chosen.module_dyn_mpa)) {
      selection = 'mesures_sans_module'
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
    module_dyn_mpa: module,
    provenance_module: provenance,
    validite,
    selection_resultat: selection,
    sollicitations,
  }
}

function missingData(row, draft) {
  if (!row.validite) return []
  const missing = []
  if (draft.mode_acquisition === MODE_RAW) {
    if (row.selection_resultat === 'plusieurs_retenues') missing.push('Une seule sollicitation retenue')
    if (row.selection_resultat === 'aucune_retenue') missing.push('Sollicitation retenue')
    if (row.selection_resultat === 'mesures_sans_module' || row.selection_resultat === 'retenue_sans_mesure') {
      missing.push('Module : formule Dynaplaque non implémentée')
    }
    return missing
  }
  if (exploitableModule(row.module_dyn_mpa) == null) missing.push('Module exploitable')
  if (!text(draft.materiel) && !draft.equipment_id) missing.push('Équipement utilisé')
  if (!text(row.identification_mesure)) missing.push('Identification de la mesure')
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
  const module = exploitableModule(row.module_dyn_mpa)
  const objective = objectiveOf(row, sheetCriterion)
  if (module == null || objective == null) return 'non_evaluee'
  return module >= objective ? 'conforme' : 'non_conforme'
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
    formule_module: PLD_ENGINE.formuleModule,
    domaine_mesure_mpa: PLD_ENGINE.domaineMesureMpa,
    coefficients_appliques: false,
    equipement_utilise_id: draft.equipment_id ?? null,
    equipement_prevu: draft.equipement_prevu || draft.preparation?.equipement_prevu || null,
  }
}

export function computePldResultats(raw) {
  const draft = unwrapPldPayload(raw)
  const rawMode = draft.mode_acquisition === MODE_RAW
  const moduleMin = gatedCriterion(draft, 'module_dyn', draft.critere_module_dyn_min_mpa)
  const points = draft.points.map((row) => {
    const evaluated = rawMode ? evaluateRawPoint(row) : evaluateResultsPoint(row)
    return {
      ...evaluated,
      donnees_manquantes: missingData(evaluated, draft),
      conformite: contractualStatus(evaluated, moduleMin),
    }
  })
  const values = points.map((row) => exploitableModule(row.module_dyn_mpa)).filter((value) => value != null)
  const summary = descriptiveSummary(values, 1)
  const judged = points.filter((row) => exploitableModule(row.module_dyn_mpa) != null && objectiveOf(row, moduleMin) != null)
  const taux = judged.length
    ? rnd((judged.filter((row) => row.conformite === 'conforme').length / judged.length) * 100, 0)
    : null
  return {
    ...draft,
    moteur_pld: PLD_ENGINE.id,
    formule_module: PLD_ENGINE.formuleModule,
    parametres_utilises: parametersUsed(draft),
    points,
    moyenne_module_dyn_mpa: summary.mean,
    valeur_min_mpa: summary.min,
    valeur_max_mpa: summary.max,
    taux_conformes_percent: taux,
    validite: rollupValidity(points),
    conformite_contractuelle: rollupConformity(points),
    nb_points: values.length,
  }
}

export function serializePldPayload(raw) {
  const computed = computePldResultats(raw)
  const {
    ev2_mpa: _ignoredPoint,
    moyenne_ev2_mpa: _ignoredMean,
    critere_ev2_min_mpa: _ignoredCriterion,
    ...rest
  } = computed
  const method = PORTANCE_METHODS.PLD
  return {
    ...rest,
    famille: PORTANCE_FAMILY,
    calcul_version: PORTANCE_CALCUL_VERSION,
    moteur_pld: PLD_ENGINE.id,
    formule_module: PLD_ENGINE.formuleModule,
    grandeur: method.grandeur,
    unite: method.unit,
    norme: method.norme,
    points: computed.points.map((row, index) => {
      const { ev2_mpa: _legacy, ...point } = row
      const parsed = num(row.module_dyn_mpa)
      return {
        ...point,
        point_no: text(row.point_no) || String(index + 1),
        point: text(row.point_no) || String(index + 1),
        module_dyn_mpa: parsed ?? row.module_dyn_mpa,
        observation: text(row.observation),
      }
    }),
  }
}
