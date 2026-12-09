/**
 * Sélection d’édition saisonnière — réutilisable (accueil maintenant ;
 * décorations internes plus tard, hors Mission 02).
 *
 * Force (dev / validation) :
 * - URL `?edition=default|noel|nouvel-an`
 * - localStorage `ralab_accueil_edition_force`
 *
 * Les fenêtres d’activation automatique définitives restent à valider par Marco.
 */

export const SEASONAL_EDITION_IDS = ['default', 'noel', 'nouvel-an']

export const SEASONAL_FORCE_STORAGE_KEY = 'ralab_accueil_edition_force'

/** Périodes candidates (non activées tant que `autoEnabled` est false). */
export const SEASONAL_PERIODS = {
  noel: {
    id: 'noel',
    // Europe/Paris — à valider
    startMonth: 12,
    startDay: 1,
    endMonth: 12,
    endDay: 26,
    autoEnabled: false,
  },
  'nouvel-an': {
    id: 'nouvel-an',
    startMonth: 12,
    startDay: 27,
    endMonth: 1,
    endDay: 7,
    autoEnabled: false,
  },
}

function normalizeEditionId(value) {
  const id = String(value || '').trim().toLowerCase()
  return SEASONAL_EDITION_IDS.includes(id) ? id : null
}

export function readForcedSeasonalEdition(searchParams) {
  if (searchParams) {
    const fromQuery = normalizeEditionId(
      typeof searchParams.get === 'function' ? searchParams.get('edition') : searchParams.edition,
    )
    if (fromQuery) return fromQuery
  }

  try {
    return normalizeEditionId(window.localStorage.getItem(SEASONAL_FORCE_STORAGE_KEY))
  } catch {
    return null
  }
}

export function writeForcedSeasonalEdition(editionId) {
  const id = normalizeEditionId(editionId)
  try {
    if (!id || id === 'default') {
      window.localStorage.removeItem(SEASONAL_FORCE_STORAGE_KEY)
    } else {
      window.localStorage.setItem(SEASONAL_FORCE_STORAGE_KEY, id)
    }
  } catch {
    // ignore
  }
  return id || 'default'
}

function dateInPeriod(date, period) {
  const month = date.getMonth() + 1
  const day = date.getDate()
  const start = period.startMonth * 100 + period.startDay
  const end = period.endMonth * 100 + period.endDay
  const cursor = month * 100 + day
  if (start <= end) return cursor >= start && cursor <= end
  // fenêtre à cheval sur le nouvel an
  return cursor >= start || cursor <= end
}

export function resolveAutomaticSeasonalEdition(now = new Date()) {
  for (const period of Object.values(SEASONAL_PERIODS)) {
    if (!period.autoEnabled) continue
    if (dateInPeriod(now, period)) return period.id
  }
  return 'default'
}

export function resolveSeasonalEdition({ searchParams, now = new Date() } = {}) {
  const forced = readForcedSeasonalEdition(searchParams)
  if (forced) return { editionId: forced, source: 'force' }
  const automatic = resolveAutomaticSeasonalEdition(now)
  return { editionId: automatic, source: automatic === 'default' ? 'default' : 'calendar' }
}

/** Année civile affichée pour le message Nouvel An (évolutive). */
export function resolveNewYearLabel(now = new Date()) {
  const month = now.getMonth() + 1
  const year = now.getFullYear()
  // De déc. à fin de fenêtre NA : souhaiter l’année suivante si on est encore en décembre
  if (month === 12) return year + 1
  return year
}
