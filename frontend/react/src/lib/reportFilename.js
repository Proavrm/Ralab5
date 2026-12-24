const WINDOWS_FORBIDDEN = /[<>:"/\\|?*\u0000-\u001f]/g

function clean(value) {
  if (value == null) return ''
  const text = String(value).trim()
  if (!text || ['undefined', 'null', 'none'].includes(text.toLowerCase())) return ''
  return text
}

export function sanitizeFilenamePart(value) {
  return clean(value).replace(WINDOWS_FORBIDDEN, ' ').replace(/\s+/g, ' ').trim().replace(/^[. ]+|[. ]+$/g, '')
}

export function parisDateYyyymmdd(value) {
  const raw = clean(value)
  if (!raw) {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Europe/Paris',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(new Date()).replace(/-/g, '')
  }
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw.replace(/-/g, '')
  if (/^\d{8}$/.test(raw)) return raw
  const parsed = new Date(raw.includes('T') || raw.includes(' ') ? raw.replace(' ', 'T') : raw)
  if (!Number.isNaN(parsed.getTime()) && (raw.includes('T') || raw.includes(' ') || /Z|[+-]\d{2}:?\d{2}$/.test(raw))) {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Europe/Paris',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(parsed).replace(/-/g, '')
  }
  const digits = raw.replace(/\D/g, '')
  return digits.length >= 8 ? digits.slice(0, 8) : parisDateYyyymmdd('')
}

export function shortChrono(reference) {
  const text = clean(reference)
  if (!text) return ''
  const tail = text.includes('-') ? text.split('-').pop() : text
  return sanitizeFilenamePart(tail)
}

export function formatIndice(value) {
  const number = Number(value)
  const indice = Number.isFinite(number) && number > 0 ? Math.trunc(number) : 1
  return `Ind${String(indice).padStart(2, '0')}`
}

export function buildReportFilename({
  reportDate = '',
  affaireRalab = '',
  affaireNge = '',
  chrono = '',
  chantier = '',
  indice = 1,
  draft = false,
} = {}) {
  const parts = [
    parisDateYyyymmdd(reportDate),
    sanitizeFilenamePart(affaireRalab),
    sanitizeFilenamePart(affaireNge),
    shortChrono(chrono),
    sanitizeFilenamePart(chantier),
    formatIndice(indice),
  ]
  if (draft) parts.push('BROUILLON')
  const name = parts.filter(Boolean).join(' - ') || 'Rapport'
  return name.toLowerCase().endsWith('.pdf') ? name : `${name}.pdf`
}

export function reportFilenameFromConsultation({
  feuille = {},
  revision = null,
  historical = false,
  draft = false,
  indice = 1,
} = {}) {
  const frozen = revision && typeof revision === 'object' ? revision : {}
  const context = frozen.context && typeof frozen.context === 'object' ? frozen.context : {}
  if (historical && clean(context.report_filename)) {
    return clean(context.report_filename)
  }
  if (!historical && !draft && clean(feuille.report_filename)) {
    return clean(feuille.report_filename)
  }
  const source = historical ? { ...feuille, ...context, ...(frozen.subject_row || {}) } : feuille
  const approved = historical || Boolean(feuille?.validated_at && !draft)
  return buildReportFilename({
    reportDate: historical
      ? (frozen.validated_at || context.validated_at || '')
      : (approved ? (feuille?.validated_at || '') : ''),
    affaireRalab: source.affaire_reference || source.affaire_ralab || '',
    affaireNge: source.affaire_nge || '',
    chrono: source.reference || feuille.reference || '',
    chantier: source.chantier || source.affaire_chantier || '',
    indice,
    draft: historical ? false : draft,
  })
}

export function applyReportDocumentTitle(filename) {
  const next = clean(filename).replace(/\.pdf$/i, '')
  if (!next || typeof document === 'undefined') return () => {}
  const previous = document.title
  document.title = next
  return () => {
    document.title = previous
  }
}
