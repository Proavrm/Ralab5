/** Nature choisie au dépôt générique. Le stockage reste commun. */

export const DEPOSIT_KINDS = [
  { id: 'ftp', label: 'FTP / FTAE', lienNature: 'technique', usage: 'ftp', route: 'ftp' },
  { id: 'catalogue', label: 'Catalogue de production', lienNature: 'catalogue_production', usage: 'justificatif', route: 'catalogue' },
  { id: 'complementaire', label: 'Document complémentaire', lienNature: 'autre', usage: 'justificatif', route: 'store' },
  { id: 'autre', label: 'Autre document', lienNature: 'autre', usage: 'justificatif', route: 'store' },
]

export function depositKind(id) {
  return DEPOSIT_KINDS.find((item) => item.id === id) || DEPOSIT_KINDS[0]
}

export function kindFromContext(context = {}) {
  const source = context || {}
  if (source.kind) return depositKind(source.kind).id
  if (source.catalogueImport) return 'catalogue'
  if (source.action === 'reprendre') return 'ftp'
  if (source.catalogueId && !source.referenceId && !source.reference) return 'catalogue'
  return ''
}

export function depositOpening(options = {}) {
  const { context = null, lockedKind = '', defaultKind = '' } = options || {}
  const fromContext = kindFromContext(context)
  return {
    kind: lockedKind || fromContext || defaultKind || 'ftp',
    locked: Boolean(lockedKind || fromContext),
  }
}

export function depositFields(kindId, fields = {}) {
  const kind = depositKind(kindId)
  return {
    ...fields,
    nature_depot: kind.id,
    ...(kind.usage === 'justificatif' ? { usage: 'justificatif' } : {}),
  }
}

export function routeAfterDeposit(kindId) {
  return depositKind(kindId).route
}
