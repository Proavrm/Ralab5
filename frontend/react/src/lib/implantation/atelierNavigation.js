/** Adresse commune de l'atelier pour une feuille et la publication qu'elle a enregistrée. */

export function buildImplantationAtelierPath({
  affaireId = null,
  feuilleId = null,
  representationId = null,
  revisionId = null,
} = {}) {
  const params = new URLSearchParams()
  if (affaireId) params.set('affaire', String(affaireId))
  if (representationId) params.set('representation', String(representationId))
  if (revisionId) params.set('revision', String(revisionId))
  if (feuilleId) params.set('feuille', String(feuilleId))
  const query = params.toString()
  return `/implantation/registre${query ? `?${query}` : ''}`
}
