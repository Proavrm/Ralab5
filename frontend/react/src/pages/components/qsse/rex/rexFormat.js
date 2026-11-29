const STATUS_LABELS = {
  draft: 'Préparation',
  review: 'En revue',
  validated: 'Validé',
  diffused: 'Diffusé',
}

const EVENT_LABELS = {
  created: 'Création',
  updated: 'Modification',
  member_added: 'FNC ajoutée',
  member_removed: 'FNC retirée',
  review: 'Revue',
  validated: 'Validation',
  diffused: 'Diffusion',
  reopened: 'Retour en revue',
  reused: 'Préparation réutilisée',
}

export function statusLabel(status) {
  return STATUS_LABELS[status] || status || '—'
}

export function eventLabel(kind) {
  return EVENT_LABELS[kind] || kind || '—'
}

export function displaySubject(value, fallback = '') {
  const text = String(value || '').trim()
  const other = String(fallback || '').trim()
  const bareDate = /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?)?$|^\d{2}\/\d{2}\/\d{2,4}$/
  if (text && !bareDate.test(text)) return text
  if (other && !bareDate.test(other)) return other
  return 'Sujet non renseigné'
}

export function formatFrenchDate(value) {
  const raw = String(value || '').trim()
  if (!raw) return '—'
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?/)
  if (iso) {
    const day = `${iso[3]}/${iso[2]}/${iso[1]}`
    if (iso[4] && !(iso[4] === '00' && iso[5] === '00')) return `${day} ${iso[4]}:${iso[5]}`
    return day
  }
  const french = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})/)
  if (french) return `${french[1]}/${french[2]}/${french[3]}`
  return raw
}

export function formatEuro(value) {
  if (value === null || value === undefined || value === '') return 'non renseigné'
  const number = Number(value)
  if (!Number.isFinite(number)) return 'non renseigné'
  return new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR' }).format(number)
}

export function documentHref(document) {
  if (!document?.url) return ''
  const params = new URLSearchParams({
    src: document.url,
    name: document.name || 'Document FNC',
    embed: '1',
  })
  return `/qualite/qsse/documents/view?${params.toString()}`
}
