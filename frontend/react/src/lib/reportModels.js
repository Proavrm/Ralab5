export const REPORT_MODEL_ACTUEL = 'actuel'
export const REPORT_MODEL_CONCEPT03 = 'concept03'

const CHOICES = Object.freeze({
  PMT: Object.freeze([
    Object.freeze({ id: REPORT_MODEL_ACTUEL, label: 'Modèle actuel' }),
    Object.freeze({ id: REPORT_MODEL_CONCEPT03, label: 'Concept 03' }),
  ]),
})

export function reportModelChoices(code) {
  return CHOICES[String(code || '').trim().toUpperCase()] || Object.freeze([
    Object.freeze({ id: REPORT_MODEL_ACTUEL, label: 'Modèle actuel' }),
  ])
}

export function normalizeReportModel(value, code = 'PMT') {
  const token = String(value || '').trim().toLowerCase().replace(/[\s_-]/g, '')
  const allowed = new Set(reportModelChoices(code).map((item) => item.id))
  if (token === 'concept03' && allowed.has(REPORT_MODEL_CONCEPT03)) return REPORT_MODEL_CONCEPT03
  return REPORT_MODEL_ACTUEL
}

export function reportModelStorageKey(reportId) {
  return `ralab5.reportModel.${String(reportId || '').trim()}`
}
