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

export function createAssemblage(affaireId, document) {
  return call('POST', `/implantation/affaires/${affaireId}/assemblages`, document)
}

export function openAssemblage(assemblageId) {
  return call('GET', `/implantation/assemblages/${assemblageId}`)
}

export function saveAssemblage(assemblageId, document) {
  return call('PUT', `/implantation/assemblages/${assemblageId}`, document)
}

export function publishAssemblage(assemblageId) {
  return call('POST', `/implantation/assemblages/${assemblageId}/publier`)
}

export function saveAssemblageAs(assemblageId, document) {
  return call('POST', `/implantation/assemblages/${assemblageId}/enregistrer-sous`, document)
}

export function renameAssemblage(assemblageId, body) {
  return call('PATCH', `/implantation/assemblages/${assemblageId}`, body)
}
