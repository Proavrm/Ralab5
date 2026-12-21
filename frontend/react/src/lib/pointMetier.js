/** Libellé affiché d'un point métier. Le numéro enregistré n'est pas réécrit. */

const COMPLETE = /^([A-Za-z]+)-([A-Za-z]+\d+)-P(\d+)$/
const NUMBER = /^[Pp]?(\d+)$/
const SHORT_INTERVENTION = /^[A-Za-z]+\d+$/

export function shortInterventionReference(reference) {
  const parts = String(reference || '').trim().split('-').filter(Boolean)
  for (let index = parts.length - 1; index >= 0; index -= 1) {
    if (SHORT_INTERVENTION.test(parts[index])) return parts[index].toUpperCase()
  }
  return ''
}

export function permanentPointNumber(point) {
  const raw = String(point ?? '').trim()
  const complete = raw.match(COMPLETE)
  if (complete) {
    const number = Number(complete[3])
    return number >= 1 ? number : null
  }
  const match = raw.match(NUMBER)
  if (!match) return null
  const number = Number(match[1])
  return Number.isInteger(number) && number >= 1 ? number : null
}

export function businessPointLabel({ method = 'PMT', interventionReference = '', point = '' } = {}) {
  const raw = String(point ?? '').trim()
  const complete = raw.match(COMPLETE)
  if (complete) {
    return `${complete[1].toUpperCase()}-${complete[2].toUpperCase()}-P${String(Number(complete[3])).padStart(2, '0')}`
  }
  const number = permanentPointNumber(raw)
  const intervention = shortInterventionReference(interventionReference)
  const code = String(method || '').trim().toUpperCase()
  if (code && intervention && number != null) {
    return `${code}-${intervention}-P${String(number).padStart(2, '0')}`
  }
  return raw
}

export function shownPointIdentification(point) {
  return String(point?.identification_metier || point?.identification || '').trim()
}

export function sheetPointLabel(point) {
  const number = permanentPointNumber(point)
  if (number == null) return String(point ?? '').trim()
  return `P${number}`
}

export function planPointLabel(point, method = 'PMT') {
  const sheet = sheetPointLabel(point)
  const code = String(method || 'PMT').trim().toUpperCase() || 'PMT'
  if (!sheet) return ''
  return sheet.toUpperCase().startsWith(`${code}-`) ? sheet : `${code}-${sheet}`
}
