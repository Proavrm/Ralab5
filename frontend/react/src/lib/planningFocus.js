function isoDate(value) {
  const text = String(value || '').trim()
  return /^\d{4}-\d{2}-\d{2}/.test(text) ? text.slice(0, 10) : ''
}

function todayIso(today) {
  if (today) return isoDate(today)
  const date = new Date()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

export function collectPlanningOperationDates(campaigns = [], interventions = []) {
  const dates = []
  for (const campaign of campaigns || []) {
    const start = isoDate(campaign?.date_debut_prevue || campaign?.start)
    if (start) dates.push(start)
    for (const intervention of campaign?.interventions || []) {
      const date = isoDate(intervention?.date_intervention || intervention?.start)
      if (date) dates.push(date)
    }
  }
  for (const intervention of interventions || []) {
    const date = isoDate(intervention?.date_intervention || intervention?.start)
    if (date) dates.push(date)
  }
  return [...new Set(dates)].sort()
}

export function resolvePlanningFocusDate({
  campaigns = [],
  interventions = [],
  demandeDate = '',
  contextDate = '',
  timelineOrigin = '',
  affaireOpeningDate = '',
  today = '',
} = {}) {
  const operations = collectPlanningOperationDates(campaigns, interventions)
  const context = isoDate(contextDate)
  const current = todayIso(today)
  if (operations.length) {
    if (context && operations.includes(context)) return context
    const upcoming = operations.find((date) => date >= current)
    return upcoming || operations[operations.length - 1]
  }
  return isoDate(demandeDate)
    || isoDate(timelineOrigin)
    || isoDate(affaireOpeningDate)
    || current
}
