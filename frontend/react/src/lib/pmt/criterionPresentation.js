function conclusionLabel(value) {
  if (value === 'conforme') return 'Conforme'
  if (value === 'non_conforme') return 'Non conforme'
  if (value === 'non_applicable') return 'Non applicable'
  if (value === 'provisoire') return 'Synthèse provisoire'
  return 'Non évaluée'
}

export function formatCriterionMeasure(value, unit) {
  if (value == null || value === '') return ''
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) return ''
  const formatted = numeric.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return `${formatted.replace(/\u202f|\u00a0/g, ' ')} ${unit}`
}

export function meanCriterionDetail(criterion, judgement, moyenne) {
  if (!criterion?.actif) return 'Non applicable'
  const state = conclusionLabel(judgement?.etat)
  const mean = formatCriterionMeasure(moyenne, 'mm')
  const threshold = formatCriterionMeasure(judgement?.seuil ?? criterion.pmt_moyenne_min_mm, 'mm')
  const origin = [criterion.source, criterion.reference].filter(Boolean).join(' · ')
  return [
    state,
    mean ? `moyenne ${mean}` : 'moyenne absente',
    threshold ? `seuil ${threshold}` : 'seuil absent',
    origin,
  ].filter(Boolean).join(' - ')
}
