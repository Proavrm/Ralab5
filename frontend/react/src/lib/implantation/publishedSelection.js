/**
 * Choisit une représentation publiée et une de ses révisions.
 * Un ancien canevas n’entre pas dans ce choix.
 * La dernière révision de la représentation est retenue,
 * sauf lorsqu’une révision précise est demandée.
 */

export function groupPublications(rows) {
  const groups = []
  const byId = new Map()
  for (const row of rows || []) {
    const representationId = Number(row?.representation_id)
    const revisionId = Number(row?.revision_id)
    if (!representationId || !revisionId) continue
    let group = byId.get(representationId)
    if (!group) {
      group = {
        representationId,
        name: String(row.nom || 'Assemblage'),
        referentielId: Number(row.referentiel_id) || null,
        revisions: [],
      }
      byId.set(representationId, group)
      groups.push(group)
    }
    if (!group.revisions.some((item) => item.revisionId === revisionId)) {
      group.revisions.push({
        revisionId,
        numero: Number(row.numero) || 0,
        publication_nom: String(row.publication_nom || '').trim(),
        description: String(row.publication_description || '').trim(),
        saved_at: row.saved_at || '',
      })
    }
  }
  for (const group of groups) {
    group.revisions.sort((left, right) => left.numero - right.numero || left.revisionId - right.revisionId)
  }
  return groups
}

function latestGroup(groups) {
  return groups.reduce((best, group) => {
    const bestRevision = best.revisions[best.revisions.length - 1]
    const revision = group.revisions[group.revisions.length - 1]
    return revision.revisionId > bestRevision.revisionId ? group : best
  })
}

export function selectPublished({ publications, representationId = null, revisionId = null } = {}) {
  const groups = groupPublications(publications)
  if (!groups.length) {
    return { groups, representationId: null, revisionId: null, referentielId: null }
  }
  const requestedRevision = Number(revisionId) || null
  if (requestedRevision) {
    const match = groups.find((group) => group.revisions.some((item) => item.revisionId === requestedRevision))
    if (match) {
      return {
        groups,
        representationId: match.representationId,
        revisionId: requestedRevision,
        referentielId: match.referentielId,
      }
    }
  }
  const requestedRepresentation = Number(representationId) || null
  const group = groups.find((item) => item.representationId === requestedRepresentation) || latestGroup(groups)
  const revision = group.revisions[group.revisions.length - 1]
  return {
    groups,
    representationId: group.representationId,
    revisionId: revision.revisionId,
    referentielId: group.referentielId,
  }
}
