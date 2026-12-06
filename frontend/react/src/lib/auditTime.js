const AUDIT_ZONE = 'Europe/Paris'

function spaced(value) {
  return String(value || '').replace(/\u202f|\u00a0/g, ' ').replace(/\s+/g, ' ').trim()
}

/** Affiche un horodatage d'audit en heure de Paris.
 *  Dette : ces instants sont des textes sans fuseau. Le cycle documentaire
 *  les écrit avec datetime.now(timezone.utc) dans essai_events.created_at,
 *  essai_revisions.validated_at et feuilles_terrain.validated_at.
 *  Seuls ces champs sont interprétés comme UTC. Une date métier sans heure
 *  est rendue telle quelle. Les textes écrits par datetime.now() local
 *  ne passent pas par cette fonction et ne sont pas convertis.
 */
export function formatAuditInstant(value) {
  const raw = String(value ?? '').trim()
  if (!raw) return ''
  const zoned = /(?:Z|[+-]\d{2}:?\d{2})$/.test(raw)
  const naive = raw.match(/^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::(\d{2}))?/)
  let date = null
  if (zoned) {
    const normalized = raw.includes(' ') ? raw.replace(' ', 'T') : raw
    date = new Date(normalized)
  } else if (naive) {
    date = new Date(`${naive[1]}T${naive[2]}:${naive[3] || '00'}Z`)
  } else {
    return raw
  }
  if (Number.isNaN(date.getTime())) return raw
  const formatted = new Intl.DateTimeFormat('fr-FR', {
    timeZone: AUDIT_ZONE,
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date)
  return spaced(formatted)
}
