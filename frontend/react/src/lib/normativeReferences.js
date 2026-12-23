const MISSING_LABEL = 'Référence normative à configurer'

function text(value) {
  return value == null ? '' : String(value).trim()
}

export function normativeReferencesOf(source) {
  if (!source || typeof source !== 'object') return null
  if (source.normative_references && typeof source.normative_references === 'object') {
    return source.normative_references
  }
  return null
}

export function principalNorm(references) {
  const normes = Array.isArray(references?.normes) ? references.normes : []
  return normes.find((item) => item?.role === 'principale') || null
}

export function complementaryNorms(references) {
  const normes = Array.isArray(references?.normes) ? references.normes : []
  return normes.filter((item) => item?.role === 'complementaire')
}

export function formatNormReference(item) {
  if (!item) return ''
  const code = text(item.canonical_code)
  const edition = text(item.edition_label)
  if (code && edition) return `${code} — ${edition}`
  return code || edition
}

export function realizationNormMissing(references) {
  if (!references || references.historical || references.frozen === false) return false
  const principal = principalNorm(references)
  return !principal || !principal.edition_id
}

export function realizationNormLabel(references) {
  if (!references) return ''
  if (realizationNormMissing(references)) return MISSING_LABEL
  return formatNormReference(principalNorm(references))
}

export function realizationNormHeader(references) {
  const label = realizationNormLabel(references)
  if (!label || label === MISSING_LABEL) return label
  return `(${label})`
}

export function procedureLabels(references) {
  const procedures = Array.isArray(references?.procedures) ? references.procedures : []
  return procedures.map((item) => {
    const code = text(item.code)
    const title = text(item.title)
    const version = text(item.version)
    return [code || title, version].filter(Boolean).join(' — ')
  }).filter(Boolean)
}

export async function openNormDocument(document) {
  const path = text(document?.consult_path)
  if (!path) return false
  const token = window.localStorage.getItem('ralab_token')
  const response = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    credentials: 'same-origin',
  })
  if (!response.ok) return false
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  window.open(url, '_blank', 'noopener')
  window.setTimeout(() => URL.revokeObjectURL(url), 60000)
  return true
}
