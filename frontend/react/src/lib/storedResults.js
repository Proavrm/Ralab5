/** Apresenta o resultado gravado enquanto as medições não foram editadas. */

export function presentStoredCalculations(stored, computed, keys) {
  const source = stored && typeof stored === 'object' ? stored : {}
  const live = computed && typeof computed === 'object' ? computed : {}
  const next = { ...live }
  for (const key of keys) {
    const value = source[key]
    if (value !== undefined && value !== null && value !== '') next[key] = value
  }
  return next
}

export function presentStoredSummary(storedSummary, liveSummary, unchanged) {
  if (
    unchanged
    && storedSummary
    && typeof storedSummary === 'object'
    && !Array.isArray(storedSummary)
    && Object.keys(storedSummary).length
  ) {
    return storedSummary
  }
  return liveSummary
}
