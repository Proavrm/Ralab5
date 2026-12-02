import { getTokenFromStorage } from './api'

export class ImplantationRequestError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function call(method, path, body) {
  const headers = { 'Content-Type': 'application/json' }
  const token = getTokenFromStorage()
  if (token) headers.Authorization = `Bearer ${token}`
  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch (error) {
    throw new ImplantationRequestError(0, 'Erreur réseau.')
  }
  if (response.status === 401) throw new ImplantationRequestError(401, 'Session expirée.')
  if (!response.ok) {
    let detail = ''
    try {
      const payload = await response.json()
      detail = typeof payload.detail === 'string' ? payload.detail : ''
    } catch {
      detail = ''
    }
    throw new ImplantationRequestError(response.status, detail || 'Erreur d’enregistrement.')
  }
  return response.json()
}

export const AFFAIRE_AVAILABILITY_KEY = ['implantation-affaire-disponibilite']

export function listAffaireDisponibilite() {
  return call('GET', '/implantation/disponibilite-affaires')
}

export function listAssemblages(affaireId) {
  return call('GET', `/implantation/affaires/${affaireId}/assemblages`)
}

export function listPublications(affaireId) {
  return call('GET', `/implantation/affaires/${affaireId}/publications`)
}

export function createAssemblage(affaireId, document) {
  return call('POST', `/implantation/affaires/${affaireId}/assemblages`, document)
}

export function openAssemblage(assemblageId) {
  return call('GET', `/implantation/assemblages/${assemblageId}`)
}

export function saveAssemblage(assemblageId, document) {
  return call('PUT', `/implantation/assemblages/${assemblageId}`, document)
}

export function publishAssemblage(assemblageId, body) {
  return call('POST', `/implantation/assemblages/${assemblageId}/publier`, body)
}

export function describePublication(revisionId, body) {
  return call('PATCH', `/implantation/revisions/${revisionId}`, body)
}

export function saveAssemblageAs(assemblageId, document) {
  return call('POST', `/implantation/assemblages/${assemblageId}/enregistrer-sous`, document)
}

export function validateSpatialOrigin(assemblageId) {
  return call('POST', `/implantation/assemblages/${assemblageId}/valider-origine`)
}

export function validateSpatialRecalage(assemblageId) {
  return call('POST', `/implantation/assemblages/${assemblageId}/valider-recalage`)
}

export function cancelSpatialRecalage(assemblageId) {
  return call('POST', `/implantation/assemblages/${assemblageId}/annuler-recalage`)
}

export function designateSpatialReference(revisionId) {
  return call('POST', `/implantation/revisions/${revisionId}/designer-reference`)
}

export function createSpecificPlan(revisionId, nom) {
  return call('POST', `/implantation/revisions/${revisionId}/plan-specifique`, { nom })
}

export function renameAssemblage(assemblageId, body) {
  return call('PATCH', `/implantation/assemblages/${assemblageId}`, body)
}

export function openPublishedRevision(revisionId) {
  return call('GET', `/implantation/revisions/${revisionId}`)
}

export function listPoints(assemblageId, revisionId) {
  const query = revisionId ? `?revision_id=${encodeURIComponent(revisionId)}` : ''
  return call('GET', `/implantation/assemblages/${assemblageId}/points${query}`)
}

export function listAffairePoints(affaireId) {
  return call('GET', `/implantation/affaires/${affaireId}/points`)
}

export function readPlanGeneral(affaireId) {
  return call('GET', `/implantation/affaires/${affaireId}/plan-general`)
}

export function designatePlanGeneral(affaireId, body) {
  return call('PUT', `/implantation/affaires/${affaireId}/plan-general`, body)
}

export function attachPointRevision(pointId, revisionId) {
  return call('POST', `/implantation/points/${pointId}/rattachement`, { revision_id: revisionId })
}

export function createPoint(assemblageId, point) {
  return call('POST', `/implantation/assemblages/${assemblageId}/points`, point)
}

export function updatePoint(pointId, point) {
  return call('PATCH', `/implantation/points/${pointId}`, point)
}

export function deletePoint(pointId) {
  return call('DELETE', `/implantation/points/${pointId}`)
}

export function associatePoint(pointId, body) {
  return call('POST', `/implantation/points/${pointId}/association`, body)
}

export function pmtImplantationContext(feuilleId) {
  return call('GET', `/implantation/pmt/feuilles/${feuilleId}`)
}

export function prepareImplantationRestitution(feuilleId, revisionId) {
  return call('POST', `/implantation/pmt/feuilles/${feuilleId}/restitution`, { revision_id: revisionId })
}

export function readImplantationRestitution(feuilleId) {
  return call('GET', `/implantation/pmt/feuilles/${feuilleId}/restitution`)
}

export function listInterventionRepresentations(interventionId) {
  return call('GET', `/implantation/interventions/${interventionId}/representations`)
}

export function associateInterventionRepresentation(interventionId, representationId) {
  return call('POST', `/implantation/interventions/${interventionId}/representations`, {
    representation_id: representationId,
  })
}

export function dissociateInterventionRepresentation(interventionId, representationId) {
  return call('DELETE', `/implantation/interventions/${interventionId}/representations/${representationId}`)
}
