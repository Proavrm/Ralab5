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
  if (context.kind) return depositKind(context.kind).id
  if (context.catalogueImport) return 'catalogue'
  if (context.referenceId || context.reference || context.action === 'deposer' || context.action === 'reprendre') {
    return 'ftp'
  }
  if (context.catalogueId && !context.referenceId) return 'catalogue'
  return ''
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
