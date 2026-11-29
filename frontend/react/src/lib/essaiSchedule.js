/** Retard d'un essai, toutes méthodes.

Une échéance prévisionnelle est un champ explicitement prévu.
La date d'essai, la date de début, la date de création et l'ancienneté
ne deviennent pas un retard. L'absence d'échéance ne crée pas de retard.
Des mesures présentes ne terminent pas l'essai à elles seules.
*/

import { consultationStatus, isEssaiInProgress, isEssaiToLaunch } from './essaiConsultation.js'

export function plannedDueDate(row) {
  return String(row?.datePrevue || row?.date_prevue || row?.echeance || row?.date_echeance || '').trim()
}

export function essaiStillToRealize(status) {
  return isEssaiToLaunch(status) || isEssaiInProgress(status) || consultationStatus(status) === 'a lancer' || consultationStatus(status) === 'a realiser'
}

export function describeEssaiDelay(row, dayDiff) {
  const due = plannedDueDate(row)
  if (!due || !essaiStillToRealize(row?.status)) return ''
  const diff = dayDiff(due)
  if (diff == null || diff >= 0) return ''
  if (diff === -1) return '1 j de retard'
  return `${Math.abs(diff)} j de retard`
}
