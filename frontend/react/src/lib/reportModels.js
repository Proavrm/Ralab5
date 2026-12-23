export const REPORT_MODEL_ACTUEL = 'actuel'
export const REPORT_MODEL_CONCEPT03 = 'concept03'
export const REPORT_MODEL_CONCEPT04 = 'concept04'

const CONCEPT03_CHOICE = Object.freeze([
  Object.freeze({ id: REPORT_MODEL_ACTUEL, label: 'Modèle actuel' }),
  Object.freeze({ id: REPORT_MODEL_CONCEPT03, label: 'Concept 03' }),
])

const PMT_CHOICE = Object.freeze([
  Object.freeze({ id: REPORT_MODEL_ACTUEL, label: 'Modèle actuel' }),
  Object.freeze({ id: REPORT_MODEL_CONCEPT03, label: 'Concept 03' }),
  Object.freeze({ id: REPORT_MODEL_CONCEPT04, label: 'Concept 04' }),
])

const CHOICES = Object.freeze({
  PMT: PMT_CHOICE,
  PL: CONCEPT03_CHOICE,
  PLD: CONCEPT03_CHOICE,
  WES: CONCEPT03_CHOICE,
})

export function reportModelLabel(value) {
  const token = String(value || '').trim().toLowerCase().replace(/[\s_-]/g, '')
  if (token === REPORT_MODEL_CONCEPT04) return 'Concept 04'
  if (token === REPORT_MODEL_CONCEPT03) return 'Concept 03'
  if (token === REPORT_MODEL_ACTUEL || token === 'modeleactuel') return 'Modèle actuel'
  return ''
}

export function reportModelChoices(code) {
  return CHOICES[String(code || '').trim().toUpperCase()] || Object.freeze([
    Object.freeze({ id: REPORT_MODEL_ACTUEL, label: 'Modèle actuel' }),
  ])
}

export function normalizeReportModel(value, code = 'PMT') {
  const token = String(value || '').trim().toLowerCase().replace(/[\s_-]/g, '')
  const allowed = new Set(reportModelChoices(code).map((item) => item.id))
  if (token === 'concept04' && allowed.has(REPORT_MODEL_CONCEPT04)) return REPORT_MODEL_CONCEPT04
  if (token === 'concept03' && allowed.has(REPORT_MODEL_CONCEPT03)) return REPORT_MODEL_CONCEPT03
  return REPORT_MODEL_ACTUEL
}

export function usesSelfContainedReport(model) {
  const token = String(model || '').trim().toLowerCase()
  return token === REPORT_MODEL_CONCEPT03 || token === REPORT_MODEL_CONCEPT04
}

export function reportModelStorageKey(reportId) {
  return `ralab5.reportModel.${String(reportId || '').trim()}`
}

export function resolveReportModel({ locked = false, stored = '', working = '', requested = '', code = 'PMT' } = {}) {
  if (locked) return normalizeReportModel(stored, code)
  const saved = String(working || '').trim()
  return normalizeReportModel(saved || requested, code)
}

export function storedPresentationModel(revision) {
  if (!revision || typeof revision !== 'object') return ''
  const snapshot = revision.payload && typeof revision.payload === 'object' ? revision.payload : {}
  const inner = snapshot.payload && typeof snapshot.payload === 'object' ? snapshot.payload : {}
  const context = revision.context && typeof revision.context === 'object' ? revision.context : {}
  const snapshotContext = snapshot.context && typeof snapshot.context === 'object' ? snapshot.context : {}
  const report = revision.report && typeof revision.report === 'object' ? revision.report : {}
  return String(
    context.presentation_model
    || snapshotContext.presentation_model
    || snapshot.presentation_model
    || inner.presentation_model
    || report.template
    || '',
  ).trim()
}
