import { publicationOptionLabel } from '@/lib/implantation/publicationLabel'

export function filterImplantations(points, filters = {}) {
  return (points || []).filter((point) => {
    if (filters.assemblage && String(point.representation_id || '') !== String(filters.assemblage)) return false
    if (filters.revision && String(point.revision_id || '') !== String(filters.revision)) return false
    if (filters.campagne && String(point.campagne_id || '') !== String(filters.campagne)) return false
    if (filters.intervention && String(point.intervention_id || '') !== String(filters.intervention)) return false
    if (filters.feuille && String(point.feuille_id || '') !== String(filters.feuille)) return false
    if (filters.methodologie && String(point.code_feuille || '') !== String(filters.methodologie)) return false
    if (filters.etat && point.etat !== filters.etat) return false
    if (filters.sansAssociation && point.objet_kind) return false
    if (filters.sansRevision && point.revision_id) return false
    return true
  })
}

function collect(points, key, label) {
  const values = new Map()
  for (const point of points || []) {
    const value = point[key]
    if (value == null || value === '') continue
    const identity = String(value)
    if (!values.has(identity)) values.set(identity, label(point))
  }
  return [...values.entries()].map(([value, text]) => ({ value, label: text }))
}

export function filterChoices(points) {
  return {
    assemblages: collect(points, 'representation_id', (point) => point.representation_nom || `Assemblage ${point.representation_id}`),
    revisions: collect(points, 'revision_id', (point) => publicationOptionLabel(point) || `Révision ${point.revision_id}`),
    campagnes: collect(points, 'campagne_id', (point) => point.campagne_reference || `Campagne ${point.campagne_id}`),
    interventions: collect(points, 'intervention_id', (point) => point.intervention_reference || `Intervention ${point.intervention_id}`),
    feuilles: collect(points, 'feuille_id', (point) => point.feuille_reference || `Feuille ${point.feuille_id}`),
    methodologies: collect(points, 'code_feuille', (point) => point.code_feuille),
  }
}
