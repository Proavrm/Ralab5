/**
 * Constat visuel commun. Chaque méthode déclare son profil.
 * Aucun emplacement n'est imposé à une méthode qui n'en a pas besoin.
 * Les conditions d'essai, les observations de mesure et les conclusions
 * restent des champs distincts. Rien n'est prérempli.
 */

export const CONSTAT_SLOTS = Object.freeze({
  description: 'description',
  etat_apparent: 'etat_apparent',
  anomalies: 'anomalies',
})

const PMT_SLOTS = Object.freeze([
  CONSTAT_SLOTS.description,
  CONSTAT_SLOTS.etat_apparent,
  CONSTAT_SLOTS.anomalies,
])

function profile(code, { statut, slots = [], grain = '', conserve = [] } = {}) {
  return Object.freeze({
    code,
    statut,
    slots: Object.freeze([...slots]),
    grain,
    conserve: Object.freeze(conserve.map((item) => Object.freeze({ ...item }))),
  })
}

const REPRISE = Object.freeze({ statut: 'reprise', slots: [], grain: '', conserve: [] })

function listed(codes, options = REPRISE) {
  return Object.fromEntries(codes.map((code) => [code, profile(code, options)]))
}

export const CONSTAT_PROFILES = Object.freeze({
  PMT: profile('PMT', {
    statut: 'operationnel',
    slots: PMT_SLOTS,
    grain: 'fiche_ou_surfaces',
    conserve: [
      { champ: 'meta.conditions_meteo', nature: 'conditions_essai' },
      { champ: 'points_rows.observations', nature: 'observation_mesure' },
      { champ: 'meta.conclusion_courte', nature: 'conclusion_technique' },
      { champ: 'meta.commentaires', nature: 'conclusion_technique' },
    ],
  }),
  ...listed(['PL', 'PLD', 'WES', 'DE', 'DF', 'FWD', 'SC', 'SO', 'VC', 'PA', 'PER', 'GEN', 'ADH', 'ACO']),
  ...listed([
    'MVA', 'CFE', 'EL', 'WE', 'GR', 'LCP', 'VBS', 'BM', 'MB', 'MBF', 'ID', 'PN',
    'IPI', 'CBRI', 'IM', 'CBR', 'ES', 'TX', 'PH', 'MO', 'CA',
  ]),
  ...listed([
    'HAP', 'AMI', 'GPR', 'DS', 'QS', 'EAU', 'INF', 'EE', 'EA', 'EXT', 'PCG',
    'ORN', 'ITSR', 'SCB', 'ARR',
  ]),
})

export function constatProfile(code) {
  return CONSTAT_PROFILES[String(code || '').trim().toUpperCase()] || null
}

function text(value) {
  if (value == null) return ''
  return String(value)
}

export function readConstat(source, slots = PMT_SLOTS) {
  const current = source?.constat_visuel
  const record = current && typeof current === 'object' && !Array.isArray(current) ? current : {}
  return Object.fromEntries(slots.map((slot) => [slot, text(record[slot])]))
}

export function constatHasContent(constat) {
  return Object.values(constat || {}).some((value) => text(value).trim())
}

export function writeConstat(source, patch, slots = PMT_SLOTS) {
  const base = source && typeof source === 'object' && !Array.isArray(source) ? source : {}
  const next = { ...readConstat(base, slots) }
  Object.entries(patch || {}).forEach(([slot, value]) => {
    if (slots.includes(slot)) next[slot] = text(value)
  })
  const stored = {}
  slots.forEach((slot) => {
    if (text(next[slot]).trim()) stored[slot] = text(next[slot])
  })
  const copy = { ...base }
  if (Object.keys(stored).length) copy.constat_visuel = stored
  else delete copy.constat_visuel
  return copy
}

export function identifiedPmtSurfaces(surfaces) {
  return (Array.isArray(surfaces) ? surfaces : []).filter((surface) => {
    if (!surface || typeof surface !== 'object') return false
    return Boolean(text(surface.identification).trim() || text(surface.partie_ouvrage).trim())
  })
}

export function pmtConstatTargets(payload) {
  const surfaces = identifiedPmtSurfaces(payload?.preparation?.surfaces)
  if (surfaces.length > 1) {
    return surfaces.map((surface) => ({
      grain: 'surface',
      id: text(surface.id),
      libelle: text(surface.identification).trim() || text(surface.partie_ouvrage).trim(),
      constat: readConstat(surface),
    }))
  }
  return [{
    grain: 'fiche',
    id: '',
    libelle: '',
    constat: readConstat(payload?.meta),
  }]
}

export function storedPmtConstats(payload) {
  return pmtConstatTargets(payload).filter((item) => constatHasContent(item.constat))
}
