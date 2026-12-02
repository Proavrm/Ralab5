/**
 * Le nom de la publication est prioritaire.
 * Une publication sans nom reste affichée « Publiée n° X ».
 * `nom` est le nom de publication sur une révision, et le nom
 * d'assemblage lorsqu'une ligne porte aussi `publication_nom`.
 */

export function publicationDate(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('fr-FR', {
    timeZone: 'Europe/Paris',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(date)
}

export function publicationName(item) {
  if (!item || typeof item !== 'object') return ''
  if (Object.prototype.hasOwnProperty.call(item, 'publication_nom')) return String(item.publication_nom || '').trim()
  if (Object.prototype.hasOwnProperty.call(item, 'revision_nom')) return String(item.revision_nom || '').trim()
  return String(item.nom || '').trim()
}

export function publicationOptionLabel(item, { suffix = '' } = {}) {
  if (!item) return suffix
  const name = publicationName(item)
  const numero = item.numero ?? item.revision_numero
  const date = publicationDate(item.saved_at || item.revision_saved_at)
  const hasNumber = numero !== undefined && numero !== null && numero !== ''
  const head = name
    ? [name, hasNumber ? `Rév. ${numero}` : '', date].filter(Boolean).join(' · ')
    : (hasNumber ? `Publiée n° ${numero}` : '')
  if (!head) return suffix
  return suffix ? `${head} · ${suffix}` : head
}

export function nextPublicationNumber(publications) {
  const highest = (publications || []).reduce(
    (max, item) => Math.max(max, Number(item?.numero) || 0),
    1,
  )
  return highest + 1
}
