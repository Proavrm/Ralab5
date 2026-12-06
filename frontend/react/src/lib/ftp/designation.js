/** Libellés métier. Les champs vides ne produisent pas de séparateur. */

function text(value) {
  return String(value ?? '').trim()
}

export function documentaryNumber(value) {
  const shown = filled(value)
  if (!shown || /^FTP\d+\.\d+$/i.test(shown)) return ''
  return shown
}

export function filled(value) {
  const shown = text(value)
  if (!shown || shown === '-' || shown === '—' || shown === '–') return ''
  return shown
}

export function joinFilled(parts, separator = ' · ') {
  return (parts || []).map(filled).filter(Boolean).join(separator)
}

function repeatsCode(value, code) {
  const shown = filled(value)
  const identity = filled(code)
  if (!shown || !identity) return false
  const rest = shown.replace(identity, '').replace(/[\s\-–—·./]+/g, '')
  return shown === identity || (shown.includes(identity) && rest === '')
}

export function productDesignation(fields = {}) {
  const code = filled(fields.code)
  const candidates = [
    fields.appellation_francaise,
    fields.designation_produit,
    fields.designation,
    fields.nom,
    fields.appellation_europeenne,
    fields.designation_commerciale,
    fields.code,
  ]
  for (const candidate of candidates) {
    const shown = filled(candidate)
    if (!shown || repeatsCode(shown, code)) continue
    return shown
  }
  return code
}

export function distinctFormulation(formulation, ...others) {
  const raw = filled(formulation)
  if (!raw) return ''
  const reduced = raw.replace(/^formule\s+/i, '').trim()
  const same = others.some((item) => {
    const other = filled(item)
    if (!other) return false
    return raw.localeCompare(other, 'fr', { sensitivity: 'accent' }) === 0
      || reduced.localeCompare(other, 'fr', { sensitivity: 'accent' }) === 0
  })
  return same ? '' : raw
}
