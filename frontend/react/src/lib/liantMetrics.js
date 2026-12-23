function parseResults(raw) {
  if (!raw) return {}
  if (typeof raw === 'object') return raw

  let value = raw
  for (let i = 0; i < 3; i += 1) {
    if (typeof value !== 'string') break
    const text = value.trim()
    if (!text) return {}
    try {
      value = JSON.parse(text)
    } catch {
      break
    }
  }
  return typeof value === 'object' && value !== null ? value : {}
}

export function parseLiantNumber(value) {
  if (value === null || value === undefined || value === '') return null
  if (typeof value === 'number') return Number.isNaN(value) ? null : value
  const text = String(value).trim().replace(',', '.')
  const direct = Number(text)
  if (!Number.isNaN(direct)) return direct
  const match = text.match(/-?\d+(?:\.\d+)?/)
  if (!match) return null
  const parsed = Number(match[0])
  return Number.isNaN(parsed) ? null : parsed
}

export function extractLiantMetrics(raw) {
  const results = parseResults(raw)
  const moyenne = results?.moyenne && typeof results.moyenne === 'object' ? results.moyenne : {}
  return {
    binder: parseLiantNumber(results?.teneur_liant_percent ?? moyenne.teneur_liant_percent),
    binderExt: parseLiantNumber(results?.teneur_liant_ext_percent ?? moyenne.teneur_liant_ext_percent),
  }
}

export function formatCompactNumber(value, digits = 2) {
  const parsed = parseLiantNumber(value)
  if (parsed === null) return '—'
  return parsed.toLocaleString('fr-FR', {
    maximumFractionDigits: digits,
    minimumFractionDigits: 0,
  })
}
