export function pilotFrequency(row) {
  if (!row) return { cadence: '', phase: '', source: '' }
  if (row.frequency_mode === 'staged_calendar') {
    const nominal = row.frequency_phase === 'nominal'
    return {
      cadence: nominal ? 'Tous les 2 ans' : 'Tous les ans',
      phase: nominal ? 'Phase biennale' : 'Phase initiale',
      source: 'Fréquence source : 1/an → 2 ans',
    }
  }
  if (row.frequency_mode === 'before_use') {
    return { cadence: 'Avant chaque utilisation', phase: '', source: '' }
  }
  const months = Number(row.periodicity_months)
  if (months === 24) return { cadence: 'Tous les 2 ans', phase: '', source: '' }
  if (months === 12) return { cadence: 'Tous les ans', phase: '', source: '' }
  if (months > 0) return { cadence: `Tous les ${months} mois`, phase: '', source: '' }
  return { cadence: row.frequency_text || '', phase: '', source: '' }
}

export function stagedFrequencyLines(plan) {
  if (!plan || plan.frequency_mode !== 'staged_calendar') return null
  const nominal = plan.frequency_phase === 'nominal'
  return {
    cadence: nominal ? 'Tous les 2 ans' : 'Tous les ans',
    source: 'Fréquence source : 1/an → 2 ans',
    phase: nominal ? 'Phase actuelle : biennale' : 'Phase initiale',
    hint: nominal ? '' : 'Passage à 2 ans sur validation',
  }
}
