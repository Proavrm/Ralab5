import { assemblyBounds } from './assemblyModel.js'
import { assemblyFromDocument } from './assemblyPersistence.js'

/** Identité de la ressource, distincte du calque, de sa matrice et de son recadrage. */
export function resourceIdentity(source = {}) {
  const fingerprint = String(source.empreinte_sha256 || source.empreinte || '').trim().toLowerCase()
  if (fingerprint) return `sha256:${fingerprint}`
  const path = String(source.source_path || source.sourcePath || '').trim()
  if (!path) return ''
  const version = String(source.document_version || source.sourceVersion || '').trim()
  const page = source.page_number ?? source.pageNumber ?? ''
  return `path:${path}|${version}|${page}`
}

export function rememberNativeSize(catalog = {}, identity, width, height) {
  const key = String(identity || '')
  const nextWidth = Number(width)
  const nextHeight = Number(height)
  if (!key || !(nextWidth > 0) || !(nextHeight > 0)) return catalog
  const current = catalog[key]
  if (current && current.width === nextWidth && current.height === nextHeight) return catalog
  return { ...catalog, [key]: { width: nextWidth, height: nextHeight } }
}

/** Complète les dimensions absentes. Ne recopie ni matrice, ni recadrage, ni publication. */
export function applyKnownNativeSizes(document, catalog = {}) {
  const layers = (document?.layers || []).map((layer) => {
    const width = Number(layer.largeur_native)
    const height = Number(layer.hauteur_native)
    if (width > 0 && height > 0) return layer
    const known = catalog[resourceIdentity(layer)]
    if (!known) return layer
    return {
      ...layer,
      largeur_native: known.width,
      hauteur_native: known.height,
    }
  })
  return { ...document, layers }
}

export function snapshotAssembly(document, catalog = {}, mode = 'revision') {
  const hydrated = applyKnownNativeSizes(document, catalog)
  const assembly = assemblyFromDocument(hydrated)
  const sources = new Map((hydrated.layers || []).map((layer) => [layer.client_key, layer]))
  return {
    ...assembly,
    snapshotRevisionId: Number(document?.revision_id) || null,
    snapshotMode: mode,
    layers: assembly.layers.map((layer) => ({
      ...layer,
      resourceIdentity: resourceIdentity(sources.get(layer.id) || {}),
    })),
  }
}

export function createResponseGate() {
  let current = 0
  return {
    issue(request = {}) {
      current += 1
      return {
        id: current,
        mode: request.mode || 'revision',
        revisionId: Number(request.revisionId) || null,
        representationId: Number(request.representationId) || null,
      }
    },
    accept(issued, revisionId) {
      if (!issued || issued.id !== current) return false
      return Number(revisionId) === Number(issued.revisionId)
    },
  }
}

export function describeGraphicSnapshot({
  mode = 'revision',
  requestedRevisionId = null,
  document = null,
  assembly = null,
  queryError = false,
  resourceError = false,
  resourcesPending = false,
} = {}) {
  const requested = Number(requestedRevisionId) || null
  const documentMatches = Boolean(document) && Number(document.revision_id) === requested
  const assemblyMatches = Boolean(assembly) && Number(assembly.snapshotRevisionId) === requested && assembly.snapshotMode === mode
  let availability = 'absent'
  if (!requested) availability = 'absent'
  else if (queryError || resourceError) availability = 'error'
  else if (!documentMatches || !assemblyMatches) availability = 'loading'
  else {
    const visible = (assembly.layers || []).filter((layer) => layer.visible !== false)
    if (!visible.length || visible.some((layer) => layer.sourceUnavailable)) availability = 'incomplete'
    else if (resourcesPending || visible.some((layer) => !(Number(layer.contentWidth) > 0) || !(Number(layer.contentHeight) > 0))) availability = 'loading'
    else availability = 'ready'
  }
  return {
    mode,
    requestedRevisionId: requested,
    loadingRevisionId: availability === 'loading' ? requested : null,
    loadedRevisionId: documentMatches ? requested : null,
    availability,
  }
}

export function spatialActionAllowed(status) {
  return Boolean(status)
    && status.availability === 'ready'
    && status.loadedRevisionId != null
    && status.loadedRevisionId === status.requestedRevisionId
}

/**
 * Cadrage de navigation du viewport.
 * Distinct du cadrage de restitution IMP11 et de la synchronisation du contenu.
 * IMP10-02 pourra retrouver une préférence à partir de cette clé.
 */
export function navigationFrameKey(mode, revisionId, assembly) {
  if (!assembly || !revisionId) return ''
  const bounds = assemblyBounds(assembly)
  if (!bounds) return ''
  const round = (value) => Math.round(Number(value) * 1000) / 1000
  return [
    'navigation',
    mode,
    Number(revisionId),
    round(bounds.minX),
    round(bounds.minY),
    round(bounds.maxX),
    round(bounds.maxY),
  ].join(':')
}

export function shouldApplyNavigationFrame(previousKey, nextKey) {
  return Boolean(nextKey) && nextKey !== previousKey
}

function samePositiveId(left, right) {
  const first = Number(left)
  const second = Number(right)
  return Number.isInteger(first) && first > 0 && first === second
}

/**
 * Décide si une liste de points peut être affichée.
 * L'identité vient de la réponse, pas de la sélection courante seule.
 * Une liste sans identité est refusée : useQuery n'expose pas queryKey.
 */
export function acceptRevisionPoints({
  viewMode = 'revision',
  payload = null,
  isPlaceholderData = false,
  selectedRepresentationId = null,
  selectedRevisionId = null,
  token = null,
  gate = null,
} = {}) {
  if (viewMode !== 'revision') return { accept: false, reason: 'vue' }
  if (isPlaceholderData) return { accept: false, reason: 'placeholder' }
  if (!payload || Array.isArray(payload) || !Array.isArray(payload.points)) {
    return { accept: false, reason: 'absent' }
  }
  if (!samePositiveId(payload.representationId, selectedRepresentationId)) {
    return { accept: false, reason: 'representation' }
  }
  if (!samePositiveId(payload.revisionId, selectedRevisionId)) {
    return { accept: false, reason: 'revision' }
  }
  if (!gate || !gate.accept(token, payload.revisionId)) {
    return { accept: false, reason: 'jeton' }
  }
  return { accept: true, points: payload.points }
}
