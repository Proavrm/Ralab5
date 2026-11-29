/** Statuts de consultation, toutes méthodes. Les formes grammaticales restent équivalentes. */

function fold(value) {
  return String(value || '')
    .trim()
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

export function consultationStatus(value) {
  const text = fold(value)
  if (text === 'planifie' || text === 'planifiee' || text === 'planifies' || text === 'planifiees') return 'planifie'
  if (text === 'programme' || text === 'programmee' || text === 'programmes' || text === 'programmees') return 'programme'
  if (text === 'importe' || text === 'importee' || text === 'importes' || text === 'importees') return 'importe'
  if (text === 'en cours') return 'en_cours'
  if (text === 'a valider') return 'a_valider'
  if (text === 'brouillon') return 'brouillon'
  if (['termine', 'terminee', 'fini', 'finie', 'realise', 'realisee'].includes(text)) return 'termine'
  return text
}

export function isEssaiToLaunch(status) {
  const key = consultationStatus(status)
  return key === 'planifie' || key === 'programme'
}

export function isEssaiClosedForConsultation(row) {
  if (isEssaiToLaunch(row?.status) || isEssaiInProgress(row?.status)) return false
  if (consultationStatus(row?.status) === 'termine') return true
  return String(row?.dateEnd || row?.date_fin || '').trim() !== ''
}

export function isEssaiActive(status) {
  const key = consultationStatus(status)
  return key === 'planifie' || key === 'programme' || key === 'en_cours'
}

export function isEssaiInProgress(status) {
  return consultationStatus(status) === 'en_cours'
}

export function isEssaiToValidate(status, lifecycleStatus = '') {
  return consultationStatus(lifecycleStatus) === 'a_valider' || consultationStatus(status) === 'a_valider'
}

export function isEssaiToReview(row) {
  if (!row?.resultLabel) return false
  if (isEssaiToValidate(row.status, row.lifecycleStatus)) return false
  if (isEssaiToLaunch(row.status) || isEssaiInProgress(row.status)) return false
  if (consultationStatus(row.status) === 'termine') return false
  return consultationStatus(row.status) === 'brouillon'
}
