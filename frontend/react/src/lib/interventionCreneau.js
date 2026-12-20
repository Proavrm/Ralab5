import { formatDate } from './utils.js'

function text(value) {
  return String(value ?? '').trim()
}

function isoDate(value) {
  const match = text(value).match(/^(\d{4}-\d{2}-\d{2})/)
  return match ? match[1] : ''
}

function clock(value) {
  const match = text(value).match(/^(\d{1,2}):(\d{2})/)
  if (!match) return ''
  return `${match[1].padStart(2, '0')}:${match[2]}`
}

function addOneDay(iso) {
  const [year, month, day] = iso.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, day))
  date.setUTCDate(date.getUTCDate() + 1)
  return date.toISOString().slice(0, 10)
}

function sameMonth(startIso, endIso) {
  return startIso.slice(0, 7) === endIso.slice(0, 7)
}

function leadingDay(startIso, endIso) {
  return sameMonth(startIso, endIso) ? startIso.slice(8, 10) : formatDate(startIso)
}

export function officialInterventionHours(record = {}, observations = {}) {
  return {
    heure_debut: text(record?.heure_debut) || text(observations?.heure_debut),
    heure_fin: text(record?.heure_fin) || text(observations?.heure_fin),
  }
}

export function interventionProgramMode(statut) {
  const normalized = text(statut).toLowerCase()
  if (normalized === 'en cours') return 'end_only'
  if ([
    'réalisée', 'realisee', 'réalisé', 'realise',
    'terminée', 'terminee', 'terminé', 'termine',
    'annulée', 'annulee',
  ].includes(normalized)) return 'forbidden'
  return 'full'
}

export function interventionRealDatesLocked(statut) {
  return interventionProgramMode(statut) === 'forbidden'
}

export function interventionCreneauFromRecord(record = {}, observations = {}) {
  const hours = officialInterventionHours(record, observations)
  const dateFin = isoDate(record?.date_fin)
  return {
    date_intervention: isoDate(record?.date_intervention),
    date_fin: dateFin,
    plusieurs_jours: Boolean(dateFin),
    ...hours,
  }
}

export function interventionCreneauPayload(form = {}) {
  const start = isoDate(form?.date_intervention)
  const end = Boolean(form?.plusieurs_jours) ? isoDate(form?.date_fin) : ''
  return {
    date_intervention: start,
    date_fin: end || null,
    heure_debut: clock(form?.heure_debut),
    heure_fin: clock(form?.heure_fin),
  }
}

export function omitOperationalHours(observations = {}) {
  if (!observations || typeof observations !== 'object') return {}
  const { heure_debut, heure_fin, ...rest } = observations
  return rest
}

export function crossesMidnight(heureDebut, heureFin) {
  const start = clock(heureDebut)
  const end = clock(heureFin)
  return Boolean(start && end && end < start)
}

export function programmationWindow(start, end, heureDebut, heureFin) {
  const begin = isoDate(start)
  if (!begin) return null
  const explicitEnd = isoDate(end)
  if (explicitEnd && explicitEnd !== begin) {
    return explicitEnd < begin
      ? { start: explicitEnd, end: begin }
      : { start: begin, end: explicitEnd }
  }
  if (!explicitEnd && crossesMidnight(heureDebut, heureFin)) {
    return { start: begin, end: addOneDay(begin) }
  }
  return { start: begin, end: begin }
}

export function programmationOutside(slot = {}, intervention = {}) {
  const mission = programmationWindow(
    intervention.date_intervention,
    intervention.plusieurs_jours ? intervention.date_fin : '',
    intervention.heure_debut,
    intervention.heure_fin,
  )
  const planned = programmationWindow(
    slot.date_prevue,
    slot.plusieurs_jours ? slot.date_fin_prevue : '',
    slot.heure_debut,
    slot.heure_fin,
  )
  if (!mission || !planned) return ''
  if (planned.start < mission.start || planned.end > mission.end) {
    const label = formatInterventionCreneau({
      date_intervention: mission.start,
      date_fin: mission.end === mission.start ? '' : mission.end,
    })
    return `Cette programmation sort de la période de l'intervention${label ? ` (${label})` : ''}.`
  }
  return ''
}

export function formatInterventionCreneau(source = {}) {
  const start = isoDate(source?.date_intervention)
  if (!start) return ''
  const end = isoDate(source?.date_fin)
  if (end && end !== start) {
    return `Du ${leadingDay(start, end)} au ${formatDate(end)}`
  }
  if (!end && crossesMidnight(source?.heure_debut, source?.heure_fin)) {
    const next = addOneDay(start)
    return `Nuit du ${leadingDay(start, next)} au ${formatDate(next)}`
  }
  return formatDate(start)
}
