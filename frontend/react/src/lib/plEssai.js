import { num, rnd } from '@/components/essais/essaiFormUi'
import { PORTANCE_CALCUL_VERSION, PORTANCE_FAMILY, PORTANCE_METHODS } from '@/lib/portanceFamily'

export const PL_EV2_EV1_NOTE = 'Le rapport EV2/EV1 est indicatif. Il n’est calculé que lorsque EV1 et EV2 sont tous les deux renseignés. EV1 n’est pas déduit de la constante du second chargement.'

/** Formule traditionnelle plaque 600 mm, second chargement 0,20 MPa. Non généralisée. */
export const PL_ENGINE = {
  id: 'pl-statique-1',
  editionReference: 'NF P 94-117-1:2000',
  edition2026: 'NF P 94-117-1:2026',
  procedure: 'cerema-plaque-600-pression-0.20-constante-90',
  diameterMm: 600,
  pressureMpa: 0.2,
  constantEv2: 90,
  domainMinMpa: 20,
  domainMaxMpa: 250,
}

export const PL_VALIDITE_LABELS = {
  mesures_incompletes: 'Mesures incomplètes',
  validite_non_verifiee: 'Validité non vérifiée',
  essai_valide: 'Essai valide',
  essai_non_valide: 'Essai non valide',
  hors_domaine: 'Hors domaine de mesure',
}

const MODE_RAW = 'mesures_brutes'
const MODE_RESULTS = 'resultats_mesures'

function text(value) {
  if (value == null) return ''
  return String(value).trim()
}

function sameNumber(value, expected) {
  const parsed = num(value)
  return parsed != null && Math.abs(parsed - expected) < 1e-9
}

function ratioEv2Ev1(ev1, ev2) {
  const first = num(ev1)
  const second = num(ev2)
  if (first == null || first === 0 || second == null) return null
  return rnd(second / first, 2)
}

function expectedForceKn(pressureMpa, diameterMm) {
  const pressure = num(pressureMpa)
  const diameter = num(diameterMm)
  if (pressure == null || diameter == null || diameter <= 0) return null
  const radius = diameter / 2
  return (pressure * Math.PI * radius * radius) / 1000
}

function settlementOf(row) {
  const direct = num(row.z2_enfoncement_mm)
  const reading = num(row.lecture_cycle2_mm)
  const factor = num(row.coefficient_instrument)
  const fromReading = reading != null && factor != null ? reading * factor : null
  if (direct != null && fromReading != null && Math.abs(direct - fromReading) > 0.02) {
    return { mm: null, conflict: true, source: '' }
  }
  if (direct != null) return { mm: direct, conflict: false, source: 'enfoncement' }
  if (fromReading != null) return { mm: fromReading, conflict: false, source: 'lecture_x_coefficient' }
  if (reading != null && factor == null) return { mm: null, conflict: false, source: 'lecture_sans_coefficient' }
  return { mm: null, conflict: false, source: '' }
}

function rawAttempted(row) {
  return [
    row.z2_enfoncement_mm,
    row.lecture_cycle2_mm,
    row.coefficient_instrument,
    row.pression_cycle2_mpa,
    row.force_cycle2_kn,
    row.z1_enfoncement_mm,
  ].some((value) => num(value) != null) || Boolean(text(row.ecart_protocole) || text(row.stabilisation_atteinte))
}

export function emptyPlPoint(index = 0) {
  return {
    id: index + 1,
    point_no: String(index + 1),
    localisation: '',
    ev1_mpa: '',
    ev2_mpa: '',
    rapport_ev2_ev1: null,
    provenance_ev1: '',
    provenance_ev2: '',
    z1_enfoncement_mm: '',
    z2_enfoncement_mm: '',
    z2_utilise_mm: null,
    lecture_cycle2_mm: '',
    coefficient_instrument: '',
    pression_cycle2_mpa: '',
    force_cycle2_kn: '',
    duree_stabilisation_s: '',
    horodatage: '',
    stabilisation_atteinte: '',
    ecart_protocole: '',
    validite: '',
    conformite: 'non_evaluee',
    observation: '',
  }
}

export function emptyPlPayload() {
  const method = PORTANCE_METHODS.PL
  return {
    famille: PORTANCE_FAMILY,
    calcul_version: PORTANCE_CALCUL_VERSION,
    moteur_pl: PL_ENGINE.id,
    edition_reference: PL_ENGINE.editionReference,
    procedure_pl: '',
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
    diametre_plaque_mm: String(PL_ENGINE.diameterMm),
    source_criteres: '',
    critere_ev2_min_mpa: '',
    critere_rapport_ev2_ev1_max: '',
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
    moyenne_ev1_mpa: null,
    moyenne_ev2_mpa: null,
    moyenne_rapport_ev2_ev1: null,
    valeur_min_mpa: null,
    valeur_max_mpa: null,
    taux_conformes_percent: null,
    validite: 'mesures_incompletes',
    conformite_contractuelle: 'non_evaluee',
    conclusion: '',
  }
}

function normalizePoint(row, index) {
  const source = row && typeof row === 'object' ? row : {}
  const pointNo = text(source.point_no || source.point || source.essai_no || '') || String(index + 1)
  return {
    ...emptyPlPoint(index),
    ...source,
    id: source.id ?? index + 1,
    point_no: pointNo,
    localisation: text(source.localisation),
    ev1_mpa: source.ev1_mpa ?? source.ev1 ?? '',
    ev2_mpa: source.ev2_mpa ?? source.ev2 ?? '',
    observation: text(source.observation || source.observations),
  }
}

export function unwrapPlPayload(raw) {
  const source = raw && typeof raw === 'object' ? raw : {}
  const points = Array.isArray(source.points) && source.points.length
    ? source.points.map((row, index) => normalizePoint(row, index))
    : emptyPlPayload().points
  const mode = text(source.mode_acquisition) === MODE_RAW ? MODE_RAW : MODE_RESULTS
  return {
    ...emptyPlPayload(),
    ...source,
    mode_acquisition: mode,
    points,
  }
}

function average(values, digits) {
  if (!values.length) return null
  return rnd(values.reduce((sum, value) => sum + value, 0) / values.length, digits)
}

function evaluateRawPoint(row, diameterMm) {
  const settlement = settlementOf(row)
  const pressureOk = sameNumber(row.pression_cycle2_mpa, PL_ENGINE.pressureMpa)
  const diameterOk = sameNumber(diameterMm, PL_ENGINE.diameterMm)
  const protocolGap = Boolean(text(row.ecart_protocole))
  const stabilization = text(row.stabilisation_atteinte).toLowerCase()
  const expectedForce = expectedForceKn(row.pression_cycle2_mpa, diameterMm)
  const force = num(row.force_cycle2_kn)
  const forceGap = expectedForce != null && force != null && Math.abs(force - expectedForce) / expectedForce > 0.02
  let ev2 = null
  let validite = 'validite_non_verifiee'
  if (!rawAttempted(row)) {
    return { ...row, ev2_mpa: '', provenance_ev2: '', z2_utilise_mm: null, validite: '', rapport_ev2_ev1: ratioEv2Ev1(row.ev1_mpa, '') }
  }
  if (settlement.conflict || settlement.mm == null || settlement.mm <= 0) {
    validite = 'mesures_incompletes'
  } else if (!diameterOk || !pressureOk) {
    validite = 'validite_non_verifiee'
  } else {
    ev2 = rnd(PL_ENGINE.constantEv2 / settlement.mm, 1)
    if (protocolGap || stabilization === 'non') validite = 'essai_non_valide'
    else if (ev2 < PL_ENGINE.domainMinMpa || ev2 > PL_ENGINE.domainMaxMpa) validite = 'hors_domaine'
    else if (stabilization !== 'oui' || forceGap) validite = 'validite_non_verifiee'
    else validite = 'essai_valide'
  }
  const ev1 = num(row.ev1_mpa)
  return {
    ...row,
    ev1_mpa: ev1 ?? row.ev1_mpa,
    provenance_ev1: ev1 != null ? 'saisi' : '',
    ev2_mpa: ev2 ?? '',
    provenance_ev2: ev2 != null ? 'calcule_ralab' : '',
    z2_utilise_mm: settlement.mm != null && settlement.mm > 0 && !settlement.conflict ? settlement.mm : null,
    validite,
    rapport_ev2_ev1: ratioEv2Ev1(ev1, ev2),
  }
}

function evaluateEnteredPoint(row) {
  const ev1 = num(row.ev1_mpa)
  const ev2 = num(row.ev2_mpa)
  if (ev1 == null && ev2 == null) {
    return { ...row, provenance_ev1: '', provenance_ev2: '', validite: '', rapport_ev2_ev1: null, z2_utilise_mm: null }
  }
  return {
    ...row,
    ev1_mpa: ev1 ?? row.ev1_mpa,
    ev2_mpa: ev2 ?? row.ev2_mpa,
    provenance_ev1: ev1 != null ? 'saisi' : '',
    provenance_ev2: ev2 != null ? 'saisi' : '',
    z2_utilise_mm: null,
    validite: ev2 == null ? 'mesures_incompletes' : 'validite_non_verifiee',
    rapport_ev2_ev1: ratioEv2Ev1(ev1, ev2),
  }
}

function gatedCriterion(draft, id, raw) {
  const flags = draft?.criteres_activation
  if (flags && Object.prototype.hasOwnProperty.call(flags, id) && flags[id] === false) return null
  return num(raw)
}

function contractualStatus(row, ev2Min, ratioMax) {
  const ev2 = num(row.ev2_mpa)
  const ratio = num(row.rapport_ev2_ev1)
  if (ev2Min == null && ratioMax == null) return 'non_evaluee'
  if (ev2Min != null && ev2 == null) return 'non_evaluee'
  if (ratioMax != null && ratio == null) return 'non_evaluee'
  if (ev2Min != null && ev2 < ev2Min) return 'non_conforme'
  if (ratioMax != null && ratio > ratioMax) return 'non_conforme'
  return 'conforme'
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

export function computePlResultats(raw) {
  const draft = unwrapPlPayload(raw)
  const rawMode = draft.mode_acquisition === MODE_RAW
  const points = draft.points.map((row) => (
    rawMode ? evaluateRawPoint(row, draft.diametre_plaque_mm) : evaluateEnteredPoint(row)
  ))
  const ev2Min = gatedCriterion(draft, 'ev2', draft.critere_ev2_min_mpa)
  const ratioMax = gatedCriterion(draft, 'ratio', draft.critere_rapport_ev2_ev1_max)
  const judged = points.map((row) => ({ ...row, conformite: contractualStatus(row, ev2Min, ratioMax) }))
  const ev1Values = judged.map((row) => num(row.ev1_mpa)).filter((value) => value != null)
  const ev2Values = judged.map((row) => num(row.ev2_mpa)).filter((value) => value != null)
  const ratioValues = judged.map((row) => num(row.rapport_ev2_ev1)).filter((value) => value != null)
  const comparable = judged.filter((row) => num(row.ev2_mpa) != null)
  const taux = ev2Min != null && comparable.length
    ? rnd((comparable.filter((row) => num(row.ev2_mpa) >= ev2Min).length / comparable.length) * 100, 0)
    : null
  return {
    ...draft,
    moteur_pl: PL_ENGINE.id,
    edition_reference: PL_ENGINE.editionReference,
    procedure_pl: rawMode ? PL_ENGINE.procedure : '',
    points: judged,
    moyenne_ev1_mpa: average(ev1Values, 1),
    moyenne_ev2_mpa: average(ev2Values, 1),
    moyenne_rapport_ev2_ev1: average(ratioValues, 2),
    valeur_min_mpa: ev2Values.length ? rnd(Math.min(...ev2Values), 1) : null,
    valeur_max_mpa: ev2Values.length ? rnd(Math.max(...ev2Values), 1) : null,
    taux_conformes_percent: taux,
    validite: rollupValidity(judged),
    conformite_contractuelle: rollupConformity(judged),
    nb_points: ev2Values.length,
  }
}

export function serializePlPayload(raw) {
  const computed = computePlResultats(raw)
  const method = PORTANCE_METHODS.PL
  return {
    ...computed,
    famille: PORTANCE_FAMILY,
    calcul_version: PORTANCE_CALCUL_VERSION,
    moteur_pl: PL_ENGINE.id,
    edition_reference: PL_ENGINE.editionReference,
    grandeur: method.grandeur,
    unite: method.unit,
    norme: method.norme,
    points: computed.points.map((row, index) => ({
      ...row,
      point_no: text(row.point_no) || String(index + 1),
      point: text(row.point_no) || String(index + 1),
      ev1_mpa: num(row.ev1_mpa) ?? row.ev1_mpa,
      ev2_mpa: num(row.ev2_mpa) ?? row.ev2_mpa,
      rapport_ev2_ev1: num(row.rapport_ev2_ev1) ?? row.rapport_ev2_ev1,
      observation: text(row.observation),
    })),
  }
}
