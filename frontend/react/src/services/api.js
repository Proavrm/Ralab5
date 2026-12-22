/**
 * services/api.js
 * Camada base para todas as chamadas à API FastAPI.
 * Todas as páginas usam este ficheiro — nunca fazer fetch directo nos componentes.
 */

import { messageFromHtmlBody, messageFromPlainBody } from '../lib/ftp/httpMessage.js'

const BASE_URL = '/api' // proxy Vite → http://127.0.0.1:8010
const CLOUDFLARE_ACCESS_TITLE = 'Cloudflare Access'
const TOKEN_COOKIE = 'ralab_token'
const TOKEN_MAX_AGE = 12 * 60 * 60

export function setAuthTokenCookie(token) {
  if (!token) return
  document.cookie = `${TOKEN_COOKIE}=${encodeURIComponent(token)}; path=/; max-age=${TOKEN_MAX_AGE}; SameSite=Lax`
}

export function clearAuthTokenCookie() {
  document.cookie = `${TOKEN_COOKIE}=; path=/; max-age=0; SameSite=Lax`
}

function clearAuthSession() {
  localStorage.removeItem('ralab_token')
  localStorage.removeItem('ralab_user')
  clearAuthTokenCookie()
}

export function clearAuthSessionLocal() {
  clearAuthSession()
}

function apiFailure(error, status) {
  const failure = new Error(formatApiErrorDetail(error?.detail) || `Erreur ${status}`)
  failure.status = status
  if (error?.detail && typeof error.detail === 'object' && !Array.isArray(error.detail)) {
    failure.ecarts = Array.isArray(error.detail.ecarts) ? error.detail.ecarts : []
    failure.code = error.detail.code || error.detail.error_code || ''
  }
  return failure
}

function formatApiErrorDetail(detail) {
  if (!detail) return ''
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg || item?.message || JSON.stringify(item)).join(' · ')
  }
  if (typeof detail === 'object') {
    return detail.msg || detail.message || JSON.stringify(detail)
  }
  return String(detail)
}

export function getApiErrorMessage(error, fallback = 'Erreur inconnue') {
  if (!error) return fallback
  if (typeof error === 'string') return error
  if (error?.message) return error.message
  return fallback
}

function buildImportFormData(file, fields = {}) {
  const formData = new FormData()
  if (file) formData.append('file', file)
  Object.entries(fields).forEach(([key, value]) => {
    if (value == null || value === '') return
    formData.append(key, String(value))
  })
  return formData
}

function handleUnauthorized() {
  clearAuthSession()
  const onLoginPage = window.location.pathname === '/login' || window.location.pathname.endsWith('/login')
  if (!onLoginPage) {
    window.location.href = '/login'
  }
  throw new Error('Session expirée.')
}

function getToken() {
  const token = localStorage.getItem('ralab_token')
  if (token) setAuthTokenCookie(token)
  return token
}

export function getTokenFromStorage() {
  return getToken()
}

/** Sync cookie from localStorage (needed for <img src="/api/storage/...">). */
export function syncAuthTokenCookieFromStorage() {
  const token = localStorage.getItem('ralab_token')
  if (token) setAuthTokenCookie(token)
  else clearAuthTokenCookie()
  return token
}

export function buildStorageUrl(storedPath) {
  let path = String(storedPath || '').trim().replace(/\\/g, '/').replace(/^\/+/, '')
  if (!path) return ''
  if (path.startsWith('http') || path.startsWith('/api/')) return path
  if (path.startsWith('/storage/')) return `/api${path}`
  path = path.replace(/^storage\//i, '')
  const encoded = encodeURI(path).replace(/#/g, '%23')
  return `/api/storage/${encoded}`
}

/** Fetch an authenticated API file and return a blob: URL (revoke when done). */
export async function fetchAuthorizedBlobUrl(url) {
  const target = String(url || '').trim()
  if (!target) return ''
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(target, { headers, credentials: 'same-origin' })
  if (res.status === 401) {
    clearAuthSession()
    window.location.href = '/login'
    const expired = new Error('Session expirée')
    expired.status = 401
    throw expired
  }
  if (!res.ok) {
    const message = res.status === 403
      ? 'Accès refusé'
      : res.status === 404
        ? 'Fichier introuvable'
        : `Photo ${res.status}`
    const error = new Error(message)
    error.status = res.status
    throw error
  }
  const blob = await res.blob()
  return URL.createObjectURL(blob)
}

/** Fetch a storage file with Bearer auth and return a blob: URL (revoke when done). */
export async function fetchAuthorizedStorageBlobUrl(storedPath) {
  const url = buildStorageUrl(storedPath)
  if (!url) return ''
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(url, { headers, credentials: 'same-origin' })
  if (res.status === 401) {
    clearAuthSession()
    window.location.href = '/login'
    throw new Error('Session expirée')
  }
  if (!res.ok) {
    throw new Error(`Storage ${res.status}`)
  }
  const blob = await res.blob()
  return URL.createObjectURL(blob)
}


function filenameFromContentDisposition(header, fallback) {
  if (!header) return fallback
  const utf = /filename\*=UTF-8''([^;]+)/i.exec(header)
  if (utf?.[1]) {
    try {
      return decodeURIComponent(utf[1].trim().replace(/^"|"$/g, ''))
    } catch {
      /* ignore */
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header)
  if (plain?.[1]) return plain[1].trim()
  return fallback
}

function redirectToCloudflareAccess() {
  const target = `${window.location.pathname}${window.location.search}${window.location.hash}` || '/'
  window.location.assign(target)
}

function isCloudflareAccessRedirect(res) {
  return res.type === 'opaqueredirect' || (res.status >= 300 && res.status < 400)
}

function buildQueryString(params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value == null || value === '') return
    search.set(key, String(value))
  })
  const query = search.toString()
  return query ? `?${query}` : ''
}

async function parseResponse(res) {
  const contentType = res.headers.get('content-type') || ''

  if (contentType.includes('text/html')) {
    const html = await res.text()

    const classified = messageFromHtmlBody(html)
    if (classified.kind === 'access' || html.includes(CLOUDFLARE_ACCESS_TITLE)) {
      redirectToCloudflareAccess()
      throw new Error('Session Cloudflare Access requise. Rechargez la page.')
    }
    throw new Error(classified.message)
  }

  if (res.status === 204) return null
  const text = await res.text()
  const trimmed = text.trim()
  if (!trimmed) return null
  if (contentType.includes('json') || trimmed.startsWith('{') || trimmed.startsWith('[')) {
    try {
      return JSON.parse(trimmed)
    } catch {
      throw new Error('Le serveur a renvoyé une réponse illisible.')
    }
  }
  throw new Error(messageFromPlainBody(trimmed))
}

async function request(method, path, body = null, extraHeaders = null) {
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (extraHeaders) Object.assign(headers, extraHeaders)

  const res = await fetch(`${BASE_URL}${path}`, {
    method,
    headers,
    credentials: 'same-origin',
    redirect: 'manual',
    body: body ? JSON.stringify(body) : undefined,
  })

  if (isCloudflareAccessRedirect(res)) {
    redirectToCloudflareAccess()
    throw new Error('Session Cloudflare Access requise. Rechargez la page.')
  }

  if (res.status === 401) {
    handleUnauthorized()
  }

  if (!res.ok) {
    const error = await parseResponse(res).catch((parseError) => ({ detail: parseError.message || res.statusText }))
    throw apiFailure(error, res.status)
  }

  return parseResponse(res)
}

/** GET public (login bootstrap) — sans JWT RaLab, mais avec cookies Cloudflare Access. */
async function publicGet(path) {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'GET',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    redirect: 'manual',
  })

  if (isCloudflareAccessRedirect(res)) {
    redirectToCloudflareAccess()
    throw new Error('Session Cloudflare Access requise. Rechargez la page.')
  }

  if (res.status === 401) {
    handleUnauthorized()
  }

  if (!res.ok) {
    const error = await parseResponse(res).catch((parseError) => ({ detail: parseError.message || res.statusText }))
    throw apiFailure(error, res.status)
  }

  return parseResponse(res)
}

function presenceHeaders(actorToken) {
  if (!actorToken) return null
  return { 'X-RaLab-Actor-Token': actorToken }
}

export const api = {
  list: (params = {}) => api.get('/feuilles-terrain?' + new URLSearchParams(params)),
  get:    (path)         => request('GET',    path),
  post:   (path, body)   => request('POST',   path, body),
  patch:  (path, body)   => request('PATCH',  path, body),
  put:    (path, body)   => request('PUT',    path, body),
  delete: (path)         => request('DELETE', path),
  postForm: async (path, formData) => {
    const headers = {}
    const token = getToken()
    if (token) headers['Authorization'] = `Bearer ${token}`

    const res = await fetch(`${BASE_URL}${path}`, {
      method: 'POST',
      headers,
      credentials: 'same-origin',
      redirect: 'manual',
      body: formData,
    })

    if (isCloudflareAccessRedirect(res)) {
      redirectToCloudflareAccess()
      throw new Error('Session Cloudflare Access requise. Rechargez la page.')
    }

    if (res.status === 401) {
      handleUnauthorized()
    }

    if (!res.ok) {
      const error = await parseResponse(res).catch((parseError) => ({ detail: parseError.message || res.statusText }))
      throw apiFailure(error, res.status)
    }

    return parseResponse(res)
  },
}

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authApi = {
  login:    (credentials) => api.post('/auth/login', credentials),
  hint:     ()            => publicGet('/auth/hint'),
  users:    ()            => publicGet('/auth/users'),
  authorizations: ()      => api.get('/auth/authorizations'),
  previewUsers: ()        => api.get('/auth/preview-users'),
  previewSession: (email) => api.post('/auth/preview-session', { email }),
  presence: ()            => api.get('/auth/presence'),
  touchPresence: (actorToken) => request('POST', '/auth/presence', {}, presenceHeaders(actorToken)),
  clearPresence: (actorToken) => request('DELETE', '/auth/presence', null, presenceHeaders(actorToken)),
  signaturePin: () => api.get('/auth/signature-pin'),
  saveSignaturePin: (body) => api.post('/auth/signature-pin', body),
  requestPinEmailCode: () => api.post('/auth/signature-pin/email-code', {}),
  confirmPinEmailCode: (code) => api.post('/auth/signature-pin/email-code/confirm', { code }),
  operatorDirectory: () => api.get('/auth/annuaire-operateurs'),
}

// ── Affaires ──────────────────────────────────────────────────────────────────
export const affairesApi = {
  list:     (params = {}) => api.get('/affaires?' + new URLSearchParams(params)),
  get:      (uid, params = {}) => api.get(`/affaires/${uid}?` + new URLSearchParams(params)),
  create:   (data)        => api.post('/affaires', data),
  update:   (uid, data)   => api.put(`/affaires/${uid}`, data),
  delete:   (uid)         => api.delete(`/affaires/${uid}`),
  nextRef:  ()            => api.get('/affaires/next-ref'),
  demandes: (uid)         => api.get(`/affaires/${uid}/demandes`),
  dossierRoot: ()         => api.get('/affaires/dossiers-root'),
  dossierStatus: (uid)    => api.get(`/affaires/${uid}/dossier-status`),
  syncDossier: (uid)      => api.post(`/affaires/${uid}/sync-dossier`, {}),
  openDossier: (uid)      => api.get(`/affaires/${uid}/open-dossier`),
  listContacts: (uid, params = {}) => api.get(`/affaires/${uid}/contacts?${new URLSearchParams(params)}`),
  listContactOrganisations: (uid) => api.get(`/affaires/${uid}/contacts/organisations`),
  createContact: (uid, data) => api.post(`/affaires/${uid}/contacts`, data),
  updateContact: (uid, contactId, data) => api.put(`/affaires/${uid}/contacts/${contactId}`, data),
  deleteContact: (uid, contactId) => api.delete(`/affaires/${uid}/contacts/${contactId}`),
  touchContact: (uid, contactId) => api.post(`/affaires/${uid}/contacts/${contactId}/touch`, {}),
  listPlanImages: (uid)   => api.get(`/affaires/${uid}/plan-images`),
  listDocuments: (uid, params = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, value]) => value != null && String(value).trim() !== ''),
    )
    const suffix = query.toString()
    return api.get(`/affaires/${uid}/documents${suffix ? `?${suffix}` : ''}`)
  },
  registerDocument: (uid, data) => api.post(`/affaires/${uid}/documents/register`, data),
  uploadDocument: (uid, file, options = {}) => {
    const form = new FormData()
    form.append('file', file)
    const documentType = String(options.documentType || '').trim()
    if (documentType) form.append('document_type', documentType)
    return api.postForm(`/affaires/${uid}/documents/upload`, form)
  },
  deleteDocument: (uid, storedPath) => api.delete(
    `/affaires/${uid}/documents/file?stored_path=${encodeURIComponent(String(storedPath || ''))}`,
  ),
  geocodeSitePlan: (uid, address, laboCode = 'SP') => {
    const query = new URLSearchParams({
      address: String(address || ''),
      labo_code: String(laboCode || 'SP'),
    })
    return api.get(`/affaires/${uid}/documents/site-plan/geocode?${query}`)
  },
  previewSitePlan: async (uid, { address, lat, lon, zoom = 16, width, height } = {}) => {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const query = new URLSearchParams({ zoom: String(zoom) })
    if (width != null) query.set('width', String(width))
    if (height != null) query.set('height', String(height))
    if (lat != null && lon != null) {
      query.set('lat', String(lat))
      query.set('lon', String(lon))
    } else if (address) {
      query.set('address', String(address))
    }
    const res = await fetch(`${BASE_URL}/affaires/${uid}/documents/site-plan/preview?${query}`, {
      headers,
      credentials: 'same-origin',
    })
    if (res.status === 401) {
      localStorage.removeItem('ralab_token')
      localStorage.removeItem('ralab_user')
      window.location.href = '/login'
      throw new Error('Session expirée')
    }
    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: res.statusText }))
      throw new Error(error.detail || `Erreur ${res.status}`)
    }
    const blob = await res.blob()
    return { blobUrl: URL.createObjectURL(blob) }
  },
  captureSitePlan: (uid, payload) => api.post(`/affaires/${uid}/documents/site-plan/capture`, payload),
  getSitePlanMeta: (uid, storedPath, { kind = 'plan' } = {}) => {
    const query = new URLSearchParams({
      stored_path: String(storedPath || ''),
      kind: String(kind || 'plan'),
    })
    return api.get(`/affaires/${uid}/documents/site-plan/meta?${query}`)
  },
  getSitePlanItinerary: (uid, { lat, lon, laboCode = 'SP' } = {}) => {
    const query = new URLSearchParams({
      lat: String(lat),
      lon: String(lon),
      labo_code: String(laboCode || 'SP'),
    })
    return api.get(`/affaires/${uid}/documents/site-plan/itinerary?${query}`)
  },
}

// ── Contacts (annuaire global) ────────────────────────────────────────────────
export const contactsApi = {
  list: (params = {}) => api.get(`/contacts?${new URLSearchParams(params)}`),
  listOrganisations: (params = {}) => api.get(`/contacts/organisations?${new URLSearchParams(params)}`),
  sync: (params = {}) => api.post(`/contacts/sync?${new URLSearchParams(params)}`, {}),
}

// ── Demandes ──────────────────────────────────────────────────────────────────
export const demandesApi = {
  list:     (params = {}) => api.get('/demandes_rst?' + new URLSearchParams(params)),
  get:      (uid)         => api.get(`/demandes_rst/${uid}`),
  navigation: (uid)       => api.get(`/demandes_rst/${uid}/navigation`),
  create:   (data)        => api.post('/demandes_rst', data),
  update:   (uid, data)   => api.put(`/demandes_rst/${uid}`, data),
  delete:   (uid)         => api.delete(`/demandes_rst/${uid}`),
  nextRef:  () => api.get('/demandes_rst/next-ref'),
  filters:  ()            => api.get('/demandes_rst/filters'),
}

// ── Passations ────────────────────────────────────────────────────────────────
export const passationsApi = {
  list:   (params = {}) => api.get('/passations?' + new URLSearchParams(params)),
  get:    (uid)         => api.get(`/passations/${uid}`),
  create: (data)        => api.post('/passations', data),
  update: (uid, data)   => api.patch(`/passations/${uid}`, data),
  delete: (uid)         => api.delete(`/passations/${uid}`),
  organizationProposal: (uid) => api.get(`/passations/${uid}/organization-proposal`),
  applyOrganizationProposal: (uid) => api.post(`/passations/${uid}/organization-proposal/apply`, {}),
  readiness: (uid) => api.get(`/passations/${uid}/readiness`),
  openDemandeAffaireFolder: (uid) => api.get(`/passations/${uid}/open-demande-affaire-folder`),
  demandesPreview: (uid) => api.get(`/passations/${uid}/demandes-preview`),
  demandes: (uid) => api.get(`/passations/${uid}/demandes`),
  linkableDemandes: (uid) => api.get(`/passations/${uid}/demandes-linkable`),
  generateDemandes: (uid) => api.post(`/passations/${uid}/demandes-generate`, {}),
  linkDemande: (uid, data) => api.post(`/passations/${uid}/link-demande`, data),
}

// ── DST ───────────────────────────────────────────────────────────────────────
export const dstApi = {
  status: () => api.get('/dst/status'),
  list: (params = {}) => api.get('/dst?' + new URLSearchParams(params)),
  search: (q) => api.get(`/dst/search?q=${encodeURIComponent(q)}`),
  get: (rowId) => api.get(`/dst/${rowId}`),
  update: (rowId, data) => api.patch(`/dst/${rowId}`, { data }),
  importFile: (file, sheetName = 'ExcelMergeQuery') => {
    const query = sheetName ? `?sheet_name=${encodeURIComponent(sheetName)}` : ''
    return api.postForm(`/dst/import${query}`, buildImportFormData(file))
  },
}

// ── Import essais terrain (Tools) ─────────────────────────────────────────────
export const importEssaisApi = {
  dePreview: (payload) => api.post('/import-essais-de/preview', payload),
  dePreviewUpload: (file, fields = {}) =>
    api.postForm('/import-essais-de/preview-upload', buildImportFormData(file, fields)),
  deImportSheet: (payload) => api.post('/import-essais-de/import-sheet', payload),
  deImportSheetUpload: (file, fields = {}) =>
    api.postForm('/import-essais-de/import-sheet-upload', buildImportFormData(file, fields)),
  scPreviewUpload: (file, fields = {}) =>
    api.postForm('/import-sc/preview', buildImportFormData(file, fields)),
  scMaterialize: (file, fields = {}) =>
    api.postForm('/import-sc/materialize', buildImportFormData(file, fields)),
}

// ── Outils admin (ToolsPage) ──────────────────────────────────────────────────
export const toolsApi = {
  initSecurityDb: () => api.post('/admin/init-security', {}),
  runMigration: () => api.post('/admin/migrate', {}),
  syncDstToAffaires: () => api.post('/admin/dst-to-affaires', {}),
}

// ── Planning ──────────────────────────────────────────────────────────────────
export const planningApi = {
  list:   ()            => api.get('/planning/demandes'),
  update: (uid, data)   => api.patch(`/planning/demandes/${uid}`, data),
  listItems: ()         => api.get('/planning/items'),
  updateItem: (kind, uid, data) => api.patch(`/planning/items/${encodeURIComponent(kind)}/${uid}`, data),
}

export const feuilleMissionApi = {
  touchJournee: (data) => api.post('/feuille-mission/journee/touch', data),
  getJourneeSnapshotHash: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null).map(([k, v]) => [k, String(v)]),
    ).toString()
    return api.get(`/feuille-mission/journee/snapshot-hash${qs ? `?${qs}` : ''}`)
  },
}

// ── Calculs de dimensionnement ──────────────────────────────────────────────
export const calculsApi = {
  summary: (params = {}) => api.get('/calculs/summary' + buildQueryString(params)),
  list: (params = {}) => api.get('/calculs/calculations' + buildQueryString(params)),
  get: (id) => api.get(`/calculs/calculations/${id}`),
  create: (data) => api.post('/calculs/calculations', data),
  update: (id, data) => api.patch(`/calculs/calculations/${id}`, data),
  remove: (id) => api.delete(`/calculs/calculations/${id}`),
  duplicate: (id) => api.post(`/calculs/calculations/${id}/duplicate`, {}),
  updateAlize: (id, data) => api.patch(`/calculs/calculations/${id}/alize`, data),
  runReglementaire: (id) => api.post(`/calculs/calculations/${id}/alize/run-reglementaire`, {}),
  runMecanique: (id) => api.post(`/calculs/calculations/${id}/alize/run-mecanique`, {}),
  runGel: (id) => api.post(`/calculs/calculations/${id}/alize/run-gel`, {}),
  runComplet: (id) => api.post(`/calculs/calculations/${id}/alize/run-complet`, {}),
  specialLoadPresets: () => api.get('/calculs/special-load-presets'),
  runSpecialLoad: (id) => api.post(`/calculs/calculations/${id}/alize/run-special-load`, {}),
  runSpecialMatrix: (id, data) => api.post(`/calculs/calculations/${id}/alize/run-special-matrix`, data),
  runSpecialDamage: (id) => api.post(`/calculs/calculations/${id}/alize/run-special-damage`, {}),
  runSpecialFatigueMatrix: (id, data) => api.post(`/calculs/calculations/${id}/alize/run-special-fatigue-matrix`, data),
  searchReferences: (params = {}) => api.get('/calculs/references/alize' + buildQueryString(params)),
  getReference: (refId) => api.get(`/calculs/references/alize/${refId}`),
  catalogs: () => api.get('/calculs/catalogs/alize'),
  createFromReference: (refId, params = {}) =>
    api.post(`/calculs/references/alize/${refId}/create-calculation` + buildQueryString(params), {}),
  applyReference: (id, data) => api.post(`/calculs/calculations/${id}/apply-reference`, data),
  async openFiche(id) {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetch(`${BASE_URL}/calculs/calculations/${id}/fiche.pdf?inline=1`, {
      method: 'GET',
      headers,
      credentials: 'same-origin',
      redirect: 'manual',
    })
    if (isCloudflareAccessRedirect(res)) {
      redirectToCloudflareAccess()
      throw new Error('Session Cloudflare Access requise. Rechargez la page.')
    }
    if (res.status === 401) handleUnauthorized()
    if (!res.ok) throw new Error(`Erreur fiche ${res.status}`)
    const blob = await res.blob()
    const url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }))
    window.open(url, '_blank', 'noopener,noreferrer')
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  },
  async downloadFichesPdf(ids) {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const selected = (ids || []).map((id) => Number(id)).filter((id) => Number.isFinite(id))
    if (!selected.length) throw new Error('Aucun calcul sélectionné')
    const res = await fetch(`${BASE_URL}/calculs/fiches.pdf?ids=${selected.join(',')}`, {
      method: 'GET',
      headers,
      credentials: 'same-origin',
      redirect: 'manual',
    })
    if (isCloudflareAccessRedirect(res)) {
      redirectToCloudflareAccess()
      throw new Error('Session Cloudflare Access requise. Rechargez la page.')
    }
    if (res.status === 401) handleUnauthorized()
    if (!res.ok) throw new Error(`Erreur PDF ${res.status}`)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filenameFromContentDisposition(res.headers.get('Content-Disposition'), 'fiches-alize.pdf')
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  },
  async downloadFichePdf(id) {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetch(`${BASE_URL}/calculs/calculations/${id}/fiche.pdf`, {
      method: 'GET',
      headers,
      credentials: 'same-origin',
      redirect: 'manual',
    })
    if (isCloudflareAccessRedirect(res)) {
      redirectToCloudflareAccess()
      throw new Error('Session Cloudflare Access requise. Rechargez la page.')
    }
    if (res.status === 401) handleUnauthorized()
    if (!res.ok) throw new Error(`Erreur PDF ${res.status}`)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filenameFromContentDisposition(res.headers.get('Content-Disposition'), `calcul_${id}.pdf`)
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  },
}

// ── Avis technique (templates data-driven) ─────────────────────────────────
export const avisTechniqueApi = {
  meta: () => api.get('/avis-technique/meta'),
  seedTemplates: (force = false) => api.post(`/avis-technique/templates/seed?force=${force ? 'true' : 'false'}`, {}),
  listTemplates: (params = {}) => api.get('/avis-technique/templates' + buildQueryString(params)),
  getTemplate: (id) => api.get(`/avis-technique/templates/${id}`),
  upsertTemplate: (data) => api.put('/avis-technique/templates', data),
  patchTemplate: (id, data) => api.patch(`/avis-technique/templates/${id}`, data),
  exportTemplate: (id) => api.get(`/avis-technique/templates/${id}/export`),
  importTemplate: (payload) => api.post('/avis-technique/templates/import', payload),
  listInstances: (params = {}) => api.get('/avis-technique/instances' + buildQueryString(params)),
  getInstance: (id) => api.get(`/avis-technique/instances/${id}`),
  createInstance: (data) => api.post('/avis-technique/instances', data),
  updateInstance: (id, data) => api.patch(`/avis-technique/instances/${id}`, data),
  refreshBindings: (id, onlyEmpty = true) =>
    api.post(`/avis-technique/instances/${id}/refresh-bindings?only_empty=${onlyEmpty ? 'true' : 'false'}`, {}),
  getBindings: (id) => api.get(`/avis-technique/instances/${id}/bindings`),
  async downloadDocx(id) {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetch(`${BASE_URL}/avis-technique/instances/${id}/export.docx`, {
      method: 'GET',
      headers,
      credentials: 'same-origin',
      redirect: 'manual',
    })
    if (isCloudflareAccessRedirect(res)) {
      redirectToCloudflareAccess()
      throw new Error('Session Cloudflare Access requise. Rechargez la page.')
    }
    if (res.status === 401) handleUnauthorized()
    if (!res.ok) throw new Error(`Erreur export Word ${res.status}`)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filenameFromContentDisposition(res.headers.get('Content-Disposition'), `avis_${id}.docx`)
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  },
}

// ── G3 missions ─────────────────────────────────────────────────────────────
export const g3Api = {
  catalogs: () => api.get('/g3/catalogs'),
  listMissions: (params = {}) => api.get('/g3/missions' + buildQueryString(params)),
  getMission: (uid) => api.get(`/g3/missions/${uid}`),
  createMission: (data) => api.post('/g3/missions', data),
  updateMission: (uid, data) => api.patch(`/g3/missions/${uid}`, data),
  getDemandePrefill: (demandeId) => api.get(`/g3/demandes/${demandeId}/prefill`),
  listByDemande: (demandeId) => api.get(`/g3/missions/by-demande/${demandeId}`),
  createDefaultProgramme: (uid) => api.post(`/g3/missions/${uid}/programme/default`, {}),
  addProgrammeItem: (uid, data) => api.post(`/g3/missions/${uid}/programme`, data),
  updateIntervention: (uid, data) => api.patch(`/g3/interventions/${uid}`, data),
  deleteIntervention: (uid) => api.delete(`/g3/interventions/${uid}`),
  promoteIntervention: (uid) => api.post(`/g3/interventions/${uid}/promote`, {}),
  createRealizedIntervention: (uid, data) => api.post(`/g3/missions/${uid}/interventions/realized`, data),
  generateG3002: (uid) => api.get(`/g3/missions/${uid}/documents/g3002`),
  generateDocumentsTable: (uid) => api.get(`/g3/missions/${uid}/documents/report-table`),
  createZone: (uid, data) => api.post(`/g3/missions/${uid}/zones`, data),
  updateZone: (uid, data) => api.patch(`/g3/zones/${uid}`, data),
  deleteZone: (uid) => api.delete(`/g3/zones/${uid}`),
  createDocument: (uid, data) => api.post(`/g3/missions/${uid}/documents`, data),
  replaceDocuments: (uid, documents) => api.put(`/g3/missions/${uid}/documents`, { documents }),
  updateDocument: (uid, data) => api.patch(`/g3/documents/${uid}`, data),
  deleteDocument: (uid) => api.delete(`/g3/documents/${uid}`),
  createDefaultObjectives: (uid) => api.post(`/g3/missions/${uid}/objectives/default`, {}),
  createObjective: (uid, data) => api.post(`/g3/missions/${uid}/objectives`, data),
  updateObjective: (uid, data) => api.patch(`/g3/objectives/${uid}`, data),
  deleteObjective: (uid) => api.delete(`/g3/objectives/${uid}`),
  createTest: (uid, data) => api.post(`/g3/missions/${uid}/tests`, data),
  updateTest: (uid, data) => api.patch(`/g3/tests/${uid}`, data),
  deleteTest: (uid) => api.delete(`/g3/tests/${uid}`),
  createPhoto: (uid, data) => api.post(`/g3/missions/${uid}/photos`, data),
  updatePhoto: (uid, data) => api.patch(`/g3/photos/${uid}`, data),
  deletePhoto: (uid) => api.delete(`/g3/photos/${uid}`),
  generateNoticeDraft: (uid, data) => api.post(`/g3/missions/${uid}/notices/draft`, {
    type: data.type,
    zone_id: data.zone_id ?? null,
    intervention_id: data.intervention_id ?? null,
  }),
  createNotice: (uid, data) => api.post(`/g3/missions/${uid}/notices`, data),
  updateNotice: (uid, data) => api.patch(`/g3/notices/${uid}`, data),
  deleteNotice: (uid) => api.delete(`/g3/notices/${uid}`),
  createDefaultHoldPoints: (uid) => api.post(`/g3/missions/${uid}/hold-points/default`, {}),
  createHoldPoint: (uid, data) => api.post(`/g3/missions/${uid}/hold-points`, data),
  updateHoldPoint: (uid, data) => api.patch(`/g3/hold-points/${uid}`, data),
  deleteHoldPoint: (uid) => api.delete(`/g3/hold-points/${uid}`),
  getMissionPlanning: (uid) => api.get(`/g3/missions/${uid}/planning`),
  createDefaultDeliverables: (uid) => api.post(`/g3/missions/${uid}/deliverables/default`, {}),
  createDeliverable: (uid, data) => api.post(`/g3/missions/${uid}/deliverables`, data),
  updateDeliverable: (uid, data) => api.patch(`/g3/deliverables/${uid}`, data),
  deleteDeliverable: (uid) => api.delete(`/g3/deliverables/${uid}`),
  previewDeliverable: (uid) => api.get(`/g3/deliverables/${uid}/preview`),
  generateG3008: (uid) => api.get(`/g3/missions/${uid}/report/g3008`),
}

// ── Work inbox ───────────────────────────────────────────────────────────────
export const workInboxApi = {
  mine:     (params = {}) => api.get('/work/inbox/me?' + new URLSearchParams(params)),
  summary:  ()            => api.get('/work/inbox/me/summary'),
  markRead: (uid)         => api.post(`/work/inbox/notifications/${uid}/read`, {}),
}

// ── Interventions ─────────────────────────────────────────────────────────────
export const interventionsApi = {
  list:   (params = {}) => api.get('/interventions?' + new URLSearchParams(params)),
  get:    (uid)         => api.get(`/interventions/${uid}`),
  create: (data)        => api.post('/interventions', data),
  update: (uid, data)   => api.put(`/interventions/${uid}`, data),
  delete: (uid)         => api.delete(`/interventions/${uid}`),
  listTypeCatalog: () => api.get('/interventions/catalog/types'),
  createTypeCatalog: (data) => api.post('/interventions/catalog/types', data),
}

export const interventionCampaignsApi = {
  list:   (params = {}) => api.get('/intervention-campaigns?' + new URLSearchParams(params)),
  get:    (uid)         => api.get(`/intervention-campaigns/${uid}`),
  create: (data)        => api.post('/intervention-campaigns', data),
  update: (uid, data)   => api.patch(`/intervention-campaigns/${uid}`, data),
  delete: (uid)         => api.delete(`/intervention-campaigns/${uid}`),
  archive:(uid)         => api.post(`/intervention-campaigns/${uid}/archive`, {}),
  listTypeCatalog: () => api.get('/intervention-campaigns/catalog/types'),
  createTypeCatalog: (data) => api.post('/intervention-campaigns/catalog/types', data),
}

// ── Échantillons ──────────────────────────────────────────────────────────────
export const echantillonsApi = {
  list:   (params = {}) => api.get('/essais/echantillons?' + new URLSearchParams(params)),
  get:    (uid)         => api.get(`/essais/echantillons/${uid}`),
  create: (data)        => api.post('/essais/echantillons', data),
  update: (uid, data)   => api.put(`/essais/echantillons/${uid}`, data),
  delete: (uid)         => api.delete(`/essais/echantillons/${uid}`),
}

// ── Prélèvements ──────────────────────────────────────────────────────────────
export const prelevementsApi = {
  list:   (params = {}) => api.get('/intervention-requalification/prelevements?' + new URLSearchParams(params)),
  get:    (uid)         => api.get(`/intervention-requalification/prelevements/${uid}`),
  update: (uid, data)   => api.patch(`/intervention-requalification/prelevements/${uid}`, data),
}

// ── Essais ────────────────────────────────────────────────────────────────────
export const consultationApi = {
  listFiches: (params = {}) => api.get('/consultation/fiches?' + new URLSearchParams(
    Object.entries(params).filter(([, value]) => value != null && value !== '').map(([key, value]) => [key, String(value)]),
  )),
}

export const essaisApi = {
  list:   (params = {}) => api.get('/essais?' + new URLSearchParams(params)),
  get:    (uid)         => api.get(`/essais/${uid}`),
  create: (data)        => api.post('/essais', data),
  update: (uid, data)   => api.patch(`/essais/${uid}`, data),
  updatePreparation: (uid, data) => api.put(`/essais/${uid}/preparation`, data),
  delete: (uid)         => api.delete(`/essais/${uid}`),
  syncInterventionEssais: (interventionId) => api.post(`/essais/interventions/${interventionId}/sync`, {}),
}

// ── Intervention requalification ─────────────────────────────────────────────
export const interventionRequalificationApi = {
  listRaw:                (params = {}) => api.get('/intervention-requalification/raw?' + new URLSearchParams(params)),
  updateRaw:              (uid, data)   => api.patch(`/intervention-requalification/raw/${uid}`, data),
  bulkNature:             (raw_ids, nature_reelle) => api.post('/intervention-requalification/raw/bulk-nature', { raw_ids, nature_reelle }),
  listPrelevements:       (params = {}) => api.get('/intervention-requalification/prelevements?' + new URLSearchParams(params)),
  createPrelevement:      (data)        => api.post('/intervention-requalification/prelevements', data),
  assignPrelevement:      (raw_ids, prelevement_id) => api.post('/intervention-requalification/prelevements/assign', { raw_ids, prelevement_id }),
  clearPrelevement:       (raw_ids)     => api.post('/intervention-requalification/prelevements/clear', { raw_ids }),
  listInterventionsReelles: (params = {}) => api.get('/intervention-requalification/interventions-reelles?' + new URLSearchParams(params)),
  createInterventionReelle: (data)      => api.post('/intervention-requalification/interventions-reelles', data),
  assignInterventionReelle: (raw_ids, intervention_reelle_id) => api.post('/intervention-requalification/interventions-reelles/assign', { raw_ids, intervention_reelle_id }),
  clearInterventionReelle:  (raw_ids)   => api.post('/intervention-requalification/interventions-reelles/clear', { raw_ids }),
  candidates:               (params = {}) => api.get('/intervention-requalification/candidates?' + new URLSearchParams(params)),
}

// ── Qualité ───────────────────────────────────────────────────────────────────
export const qualiteApi = {
  stats:      ()            => api.get('/qualite/stats'),
  qsse: {
      overview: (params = {}) => api.get('/qualite/qsse/overview?' + new URLSearchParams(params)),
      records: (params = {}) => api.get('/qualite/qsse/records?' + new URLSearchParams(params)),
    updateCell: (recordId, data) => api.patch(`/qualite/qsse/records/${Number(recordId)}`, data),
    documents: (recordId) => api.get(`/qualite/qsse/records/${Number(recordId)}/documents`),
    fncAnalysisPresentations: (params = {}) => api.get('/qualite/qsse/fnc-analysis/presentations?' + new URLSearchParams(params)),
    generateFncAnalysisPresentation: (params = {}) => api.post('/qualite/qsse/fnc-analysis/presentations/generate?' + new URLSearchParams(params), {}),
    uploadFncAnalysisPresentation: (file, params = {}) => {
      const form = new FormData()
      form.append('file', file)
      return api.postForm('/qualite/qsse/fnc-analysis/presentations?' + new URLSearchParams(params), form)
    },
    deleteFncAnalysisPresentation: (documentId) => api.delete(`/qualite/qsse/fnc-analysis/presentations/${Number(documentId)}`),
    meetings: (params = {}) => api.get('/qualite/qsse/meetings?' + new URLSearchParams(params)),
    createMeeting: (data) => api.post('/qualite/qsse/meetings', data),
    getMeeting: (id) => api.get(`/qualite/qsse/meetings/${Number(id)}`),
    updateMeeting: (id, data) => api.patch(`/qualite/qsse/meetings/${Number(id)}`, data),
    deleteMeeting: (id) => api.delete(`/qualite/qsse/meetings/${Number(id)}`),
      analysisStats: (params = {}) => api.get('/qualite/qsse/analysis-stats?' + new URLSearchParams(params)),
    corrections: (recordId) => api.get(`/qualite/qsse/records/${Number(recordId)}/corrections`),
    rexDraft: (recordId) => api.get(`/qualite/qsse/records/${Number(recordId)}/rex-draft`),
    generateRexDraft: (recordId) => api.post(`/qualite/qsse/records/${Number(recordId)}/rex-draft/generate`, {}),
    rexCases: (params = {}) => api.get('/qualite/qsse/rex/cases?' + new URLSearchParams(params)),
    rexCase: (caseId) => api.get(`/qualite/qsse/rex/cases/${Number(caseId)}`),
    createRexCase: (data) => api.post('/qualite/qsse/rex/cases', data),
    updateRexCase: (caseId, data) => api.patch(`/qualite/qsse/rex/cases/${Number(caseId)}`, data),
    addRexMembers: (caseId, recordIds) => api.post(`/qualite/qsse/rex/cases/${Number(caseId)}/members`, { record_ids: recordIds }),
    deleteRexCase: (caseId) => api.delete(`/qualite/qsse/rex/cases/${Number(caseId)}`),
    removeRexMember: (caseId, identityId) => api.delete(`/qualite/qsse/rex/cases/${Number(caseId)}/members/${Number(identityId)}`),
    rexStatus: (caseId, action) => api.post(`/qualite/qsse/rex/cases/${Number(caseId)}/status`, { action }),
    rexSources: (params = {}) => api.get('/qualite/qsse/rex/sources?' + new URLSearchParams(params)),
    rexRecurrences: () => api.get('/qualite/qsse/rex/recurrences'),
    attachStatisticalYear: (data) => api.post('/qualite/qsse/statistical-attachments', data),
    uploadDocument: (recordId, file) => {
      const form = new FormData()
      form.append('file', file)
      return api.postForm(`/qualite/qsse/records/${Number(recordId)}/documents`, form)
    },
    deleteDocument: (documentId) => api.delete(`/qualite/qsse/documents/${Number(documentId)}`),
      syncCapability: () => api.get('/qualite/qsse/sync/capability'),
      syncPreview: (file, year, scope = 'fnc_register') => {
          const form = new FormData()
          form.append('file', file)
          const params = new URLSearchParams({
              year: String(year),
              scope: String(scope || 'fnc_register'),
          })
          return api.postForm(`/qualite/qsse/sync/preview?${params}`, form)
      },
      syncDecisions: (batchId, decisions) => api.post(`/qualite/qsse/sync/batches/${Number(batchId)}/decisions`, { decisions }),
      syncApply: (batchId) => api.post(`/qualite/qsse/sync/batches/${Number(batchId)}/apply`, {}),
      refreshLive: (file, year, replaceExisting = true) => {
          const form = new FormData()
          form.append('file', file)
          const params = new URLSearchParams({
              year: String(year),
              replace_existing: replaceExisting ? 'true' : 'false',
          })
          return api.postForm(`/qualite/qsse/refresh-live?${params}`, form)
      },
  },
  equipment:  {
      list:   (params = {}) => {
          const query = new URLSearchParams(
              Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
          ).toString()
          return api.get(`/qualite/equipment${query ? `?${query}` : ''}`)
      },
      get:    (id) => api.get(`/qualite/equipment/${Number(id)}`),
      usability: (id) => api.get(`/qualite/equipment/${Number(id)}/usability`),
      create: (d) => api.post('/qualite/equipment', d),
      update: (id, d) => api.put(`/qualite/equipment/${Number(id)}`, d),
      delete: (id) => api.delete(`/qualite/equipment/${Number(id)}`),
      typeCatalog: () => api.get('/qualite/equipment/type-catalog'),
      typeSuggestions: () => api.get('/qualite/equipment/type-suggestions'),
      qualify: (payload) => api.post('/qualite/equipment/qualify', payload),
      bulkUpdate: (payload) => api.post('/qualite/equipment/bulk-update', payload),
      shareDocument: (formData) => api.postForm('/qualite/equipment/documents', formData),
      sharedDocuments: (ids) => api.get(`/qualite/equipment/documents?ids=${ids.map((id) => Number(id)).join(',')}`),
      removeSharedDocument: (data) => api.post('/qualite/equipment/documents/removal', {
          ids: (data.ids || []).map((id) => Number(id)),
          share_token: data.share_token,
      }),
      applyTypeSuggestions: (ids) => api.post('/qualite/equipment/apply-type-suggestions', { ids }),
      inventoryPreview: () => api.post('/qualite/equipment/inventory-preview', {}),
      inventoryApply: (payload) => api.post('/qualite/equipment/inventory-apply', payload),
      inventoryRollback: () => api.post('/qualite/equipment/inventory-rollback', {}),
      typeQualification: () => api.post('/qualite/equipment/type-qualification', {}),
      parkClosure: (siteScope = 'SP') => api.get(`/qualite/equipment/park-closure?site_scope=${encodeURIComponent(siteScope)}`),
      applyTypeGroup: (payload) => api.post('/qualite/equipment/type-qualification/apply', payload),
      lifeSheet: (id) => api.get(`/qualite/equipment/${Number(id)}/life-sheet`),
      commission: (id, data) => api.post(`/qualite/equipment/${Number(id)}/life/commissioning`, data),
      openLoan: (id, data) => api.post(`/qualite/equipment/${Number(id)}/life/loans`, data),
      loanProposal: (id, eventId) => api.get(`/qualite/equipment/${Number(id)}/life/loans/${Number(eventId)}`),
      closeLoan: (id, eventId, data) => api.post(`/qualite/equipment/${Number(id)}/life/loans/${Number(eventId)}/close`, data),
      transfer: (id, data) => api.post(`/qualite/equipment/${Number(id)}/life/transfers`, data),
      changeState: (id, data) => api.post(`/qualite/equipment/${Number(id)}/life/state`, data),
      openService: (id, data) => api.post(`/qualite/equipment/${Number(id)}/life/services`, data),
      closeService: (id, eventId, data) => api.post(`/qualite/equipment/${Number(id)}/life/services/${Number(eventId)}/close`, data),
      endLife: (id, data) => api.post(`/qualite/equipment/${Number(id)}/life/end`, data),
      lifeDocuments: (eventId) => api.get(`/qualite/equipment/life/${Number(eventId)}/documents`),
      uploadLifeDocument: (eventId, file, documentKind = 'autre') => {
          const form = new FormData()
          form.append('file', file)
          const kind = encodeURIComponent(documentKind || 'autre')
          return api.postForm(`/qualite/equipment/life/${Number(eventId)}/documents/upload?document_kind=${kind}`, form)
      },
      deleteLifeDocument: (documentId) => api.delete(`/qualite/equipment/life/documents/${Number(documentId)}`),
  },
  equipmentCandidates: {
      list: (role, context = {}) => {
          const params = new URLSearchParams({ role: String(role || '') })
          const onDate = typeof context === 'string' ? context : context?.onDate
          const essaiUid = typeof context === 'object' && context ? context.essaiUid : ''
          const echantillonId = typeof context === 'object' && context ? context.echantillonId : null
          const interventionId = typeof context === 'object' && context ? context.interventionId : null
          const demandeId = typeof context === 'object' && context ? context.demandeId : null
          const evaluationScope = typeof context === 'object' && context ? context.evaluationScope : ''
          if (onDate) params.set('on_date', onDate)
          if (evaluationScope) params.set('evaluation_scope', evaluationScope)
          if (essaiUid) params.set('essai_uid', String(essaiUid))
          if (echantillonId) params.set('echantillon_id', String(echantillonId))
          if (interventionId) params.set('intervention_id', String(interventionId))
          if (demandeId) params.set('demande_id', String(demandeId))
          return api.get(`/qualite/equipment-candidates?${params.toString()}`)
      },
  },
  competencySituation: {
      get: ({ method, onDate = '', evaluationScope = '', emails = [] } = {}) => {
          const params = new URLSearchParams({ method: String(method || '') })
          if (onDate) params.set('on_date', onDate)
          if (evaluationScope) params.set('evaluation_scope', evaluationScope)
          ;(Array.isArray(emails) ? emails : []).forEach((email) => {
              if (email) params.append('email', email)
          })
          return api.get(`/qualite/competency-situation?${params.toString()}`)
      },
  },
  equipmentOptions: {
      list: (params = {}) => {
          const query = new URLSearchParams(
              Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
          ).toString()

          return api.get(`/qualite/equipment-options${query ? `?${query}` : ''}`)
      },
  },
  metrology:  {
      forEquipment: (equipmentId) => api.get(`/qualite/equipment/${Number(equipmentId)}/metrology`),
      alerts: (days = 60) => api.get(`/qualite/metrology/alerts?days=${Number(days)}`),
      status: (params = {}) => {
          const query = new URLSearchParams(
              Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
          ).toString()
          return api.get(`/qualite/metrology/status${query ? `?${query}` : ''}`)
      },
      situation: (params = {}) => {
          const query = new URLSearchParams(
              Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
          ).toString()
          return api.get(`/qualite/metrology/situation${query ? `?${query}` : ''}`)
      },
      get: (id) => api.get(`/qualite/metrology/${Number(id)}`),
      create: (equipmentId, data) => api.post(`/qualite/equipment/${Number(equipmentId)}/metrology`, data),
      update: (id, data) => api.put(`/qualite/metrology/${Number(id)}`, data),
      delete: (id) => api.delete(`/qualite/metrology/${Number(id)}`),
      documents: (operationId) => api.get(`/qualite/metrology/${Number(operationId)}/documents`),
      addDocument: (operationId, data) => api.post(`/qualite/metrology/${Number(operationId)}/documents`, data),
      uploadDocument: (operationId, file, documentKind = 'certificat') => {
          const form = new FormData()
          form.append('file', file)
          const kind = encodeURIComponent(documentKind || 'certificat')
          return api.postForm(`/qualite/metrology/${Number(operationId)}/documents/upload?document_kind=${kind}`, form)
      },
      deleteDocument: (documentId) => api.delete(`/qualite/metrology/documents/${Number(documentId)}`),
  },
  metrologyPlans: {
      list: (equipmentId) => api.get(`/qualite/equipment/${Number(equipmentId)}/metrology-plans`),
      create: (equipmentId, data) => api.post(`/qualite/equipment/${Number(equipmentId)}/metrology-plans`, data),
      update: (id, data) => api.put(`/qualite/metrology-plans/${Number(id)}`, data),
      changePhase: (id, data) => api.post(`/qualite/metrology-plans/${Number(id)}/phase`, data),
      delete: (id) => api.delete(`/qualite/metrology-plans/${Number(id)}`),
      dependencies: (planIds) => api.get(`/qualite/metrology-plans/dependencies?ids=${(planIds || []).map((id) => Number(id)).join(',')}`),
      remove: (planIds, action) => api.post('/qualite/metrology-plans/removal', {
          plan_ids: (planIds || []).map((id) => Number(id)),
          action,
      }),
      applyReference: (equipmentId, referenceRuleId) => api.post(
          `/qualite/equipment/${Number(equipmentId)}/metrology-plans/from-reference`,
          { reference_rule_id: Number(referenceRuleId) },
      ),
      applySelection: (data) => api.post('/qualite/equipment/metrology-plans', {
          ...data,
          equipment_ids: (data.equipment_ids || []).map((id) => Number(id)),
      }),
  },
  metrologyReferences: {
      list: (params = {}) => {
          const query = new URLSearchParams(
              Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
          ).toString()
          return api.get(`/qualite/metrology/references${query ? `?${query}` : ''}`)
      },
      create: (data) => api.post('/qualite/metrology/references', data),
      update: (id, data) => api.put(`/qualite/metrology/references/${Number(id)}`, data),
      deactivate: (id) => api.post(`/qualite/metrology/references/${Number(id)}/deactivate`),
      parseFrequency: (frequencyText) => api.post('/qualite/metrology/references/parse', { frequency_text: frequencyText }),
      previewImport: (file) => {
          const form = new FormData()
          form.append('file', file)
          return api.postForm('/qualite/metrology/reference-import/preview', form)
      },
  },
  metrologyChecks: {
      templates: (params = {}) => {
          const query = new URLSearchParams(
              Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
          ).toString()
          return api.get(`/qualite/metrology/check-templates${query ? `?${query}` : ''}`)
      },
      createTemplate: (data) => api.post('/qualite/metrology/check-templates', data),
      updateTemplate: (id, data) => api.put(`/qualite/metrology/check-templates/${Number(id)}`, data),
      newVersion: (id) => api.post(`/qualite/metrology/check-templates/${Number(id)}/versions`),
      validateTemplate: (id, acknowledgements = []) => api.post(`/qualite/metrology/check-templates/${Number(id)}/validate`, { acknowledgements }),
      previewTemplate: (file) => {
          const form = new FormData()
          form.append('file', file)
          return api.postForm('/qualite/metrology/check-templates/preview', form)
      },
      list: (equipmentId) => api.get(`/qualite/equipment/${Number(equipmentId)}/metrology-checks`),
      open: () => api.get('/qualite/metrology/checks/open'),
      compatible: (equipmentId, planId) => api.get(`/qualite/equipment/${Number(equipmentId)}/compatible-templates${planId ? `?plan_id=${Number(planId)}` : ''}`),
      start: (equipmentId, data) => api.post(`/qualite/equipment/${Number(equipmentId)}/metrology-checks`, data),
      newConstatVersion: (id) => api.post(`/qualite/metrology/checks/${Number(id)}/constat-version`),
      get: (id) => api.get(`/qualite/metrology/checks/${Number(id)}`),
      save: (id, data) => api.put(`/qualite/metrology/checks/${Number(id)}`, data),
      finalize: (id) => api.post(`/qualite/metrology/checks/${Number(id)}/finalize`),
      validate: (id) => api.post(`/qualite/metrology/checks/${Number(id)}/validate`),
  },
  procedures: {
      list:   () => api.get('/qualite/procedures'),
      create: (d) => api.post('/qualite/procedures', d),
  },
  standards:  {
      list:   () => api.get('/qualite/standards'),
      create: (d) => api.post('/qualite/standards', d),
  },
  normes: {
      list: (params = {}) => {
          const query = new URLSearchParams(
              Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
          ).toString()
          return api.get(`/qualite/normes${query ? `?${query}` : ''}`)
      },
      get: (id) => api.get(`/qualite/normes/${Number(id)}`),
      associations: (id) => api.get(`/qualite/normes/${Number(id)}/associations`),
      methodologies: () => api.get('/qualite/normes/methodologies'),
      methodology: (code) => api.get(`/qualite/normes/methodologies/${encodeURIComponent(code)}`),
      saveMethodology: (code, data) => api.put(`/qualite/normes/methodologies/${encodeURIComponent(code)}`, data),
      subjectReferences: (kind, id) => api.get(`/qualite/references/${encodeURIComponent(kind)}/${Number(id)}`),
      subjectValidation: (kind, id) => api.get(`/qualite/references/${encodeURIComponent(kind)}/${Number(id)}/validation`),
      regularizeReferences: (kind, id, data) => api.post(`/qualite/references/${encodeURIComponent(kind)}/${Number(id)}/regularisation`, data),
      modifyReferences: (kind, id, data) => api.post(`/qualite/references/${encodeURIComponent(kind)}/${Number(id)}/modification`, data),
      familles: () => api.get('/qualite/normes/familles'),
      setFamilles: (id, codes) => api.put(`/qualite/normes/${Number(id)}/familles`, { codes }),
      setReferenceEdition: (id, editionId) => api.put(`/qualite/normes/${Number(id)}/edition-reference`, { edition_id: editionId }),
      recordVerification: (id, data) => api.post(`/qualite/normes/${Number(id)}/verifications`, data),
      decideReference: (id, data) => api.post(`/qualite/normes/${Number(id)}/edition-reference/decision`, data),
      inventoryPreview: () => api.get('/qualite/normes/documents/inventaire'),
      applyInventoryFamilies: () => api.post('/qualite/normes/familles/depuis-inventaire', {}),
      applyInventoryDocuments: () => api.post('/qualite/normes/documents/depuis-inventaire', {}),
      conformity: () => api.get('/qualite/normes/conformite'),
      updateEssaiApplication: (id, data) => api.put(`/qualite/normes/essais/${Number(id)}`, data),
      doublons: () => api.get('/qualite/normes/doublons'),
      dossier: () => api.get('/qualite/normes/dossier'),
      createDocument: (id, data) => api.post(`/qualite/normes/${Number(id)}/documents`, data),
      registerDocumentPath: (id, data) => api.post(`/qualite/normes/${Number(id)}/documents/chemin`, data),
      deposit: (id, file, editionId) => {
          const form = new FormData()
          form.append('file', file)
          if (editionId) form.append('edition_id', String(editionId))
          return api.postForm(`/qualite/normes/${Number(id)}/documents/depot`, form)
      },
      setStatus: (id, officialStatus) => api.put(`/qualite/normes/${Number(id)}/statut`, { official_status: officialStatus }),
      setDocumentStatus: (id, documentId, verificationStatus) => api.put(`/qualite/normes/${Number(id)}/documents/${Number(documentId)}/statut`, { verification_status: verificationStatus }),
      updateDocument: (id, documentId, data) => api.put(`/qualite/normes/${Number(id)}/documents/${Number(documentId)}`, data),
      create: (data) => api.post('/qualite/normes', data),
      update: (id, data) => api.put(`/qualite/normes/${Number(id)}`, data),
      createEdition: (id, data) => api.post(`/qualite/normes/${Number(id)}/editions`, data),
      updateEdition: (id, editionId, data) => api.put(`/qualite/normes/${Number(id)}/editions/${Number(editionId)}`, data),
      createAlias: (id, data) => api.post(`/qualite/normes/${Number(id)}/aliases`, data),
      deleteAlias: (id, aliasId) => api.delete(`/qualite/normes/${Number(id)}/aliases/${Number(aliasId)}`),
      remove: (id) => api.delete(`/qualite/normes/${Number(id)}`),
      removeDocument: (id, documentId) => api.delete(`/qualite/normes/${Number(id)}/documents/${Number(documentId)}`),
      previewExcel: (file) => {
          const form = new FormData()
          form.append('file', file)
          return api.postForm('/qualite/normes/import-excel/preview', form)
      },
      uploadAddress: (file) => {
          const form = new FormData()
          form.append('file', file)
          return api.postForm('/qualite/normes/import-adresse', form)
      },
      planExcel: (file) => {
          const form = new FormData()
          form.append('file', file)
          return api.postForm('/qualite/normes/import-excel/plan', form)
      },
  },
  nc:         {
      list:   () => api.get('/qualite/nc'),
      create: (d) => api.post('/qualite/nc', d),
      update: (id, d) => api.patch(`/qualite/nc/${id}`, d),
  },
}

// ── Admin ─────────────────────────────────────────────────────────────────────
export const adminApi = {
  users: {
    list:   () => api.get('/admin/users'),
    get:    (email) => api.get(`/admin/users/${encodeURIComponent(email)}`),
    create: (d) => api.post('/admin/users', d),
    update: (email, d) => api.put(`/admin/users/${encodeURIComponent(email)}`, d),
    profile: (email) => api.get(`/admin/users/${encodeURIComponent(email)}/profile`),
    updateProfile: (email, d) => api.put(`/admin/users/${encodeURIComponent(email)}/profile`, d),
    currentCompetencies: (email) => api.get(`/admin/users/${encodeURIComponent(email)}/competency-assessments/current`),
    competencyHistory: (email) => api.get(`/admin/users/${encodeURIComponent(email)}/competency-assessments`),
    createCompetencyAssessment: (email, d) => api.post(`/admin/users/${encodeURIComponent(email)}/competency-assessments`, d),
    deleteCompetencyAssessment: (email, assessmentId) => api.delete(`/admin/users/${encodeURIComponent(email)}/competency-assessments/${assessmentId}`),
    toggleActive: (email, active) => api.patch(`/admin/users/${encodeURIComponent(email)}/active`, { is_active: active }),
    authorizations: (email) => api.get(`/admin/users/${encodeURIComponent(email)}/authorizations`),
    updateAuthorizations: (email, grants) => api.put(`/admin/users/${encodeURIComponent(email)}/authorizations`, { grants }),
    pinSecurity: (email) => api.get(`/admin/users/${encodeURIComponent(email)}/pin-security`),
    authorizePinReset: (email, reason) => api.post(`/admin/users/${encodeURIComponent(email)}/pin-reset`, { reason }),
    revokePinReset: (email, reason) => api.post(`/admin/users/${encodeURIComponent(email)}/pin-reset/revoke`, { reason }),
    revokeSessions: (email) => api.post(`/admin/users/${encodeURIComponent(email)}/sessions/revoke`, {}),
  },
  pinSecurity: {
    settings: () => api.get('/admin/pin-security/settings'),
    updateSettings: (recoveryMode) => api.put('/admin/pin-security/settings', { recovery_mode: recoveryMode }),
  },
  authorizations: {
    access: () => api.get('/admin/authorizations/access'),
    matrix: () => api.get('/admin/authorizations/matrix'),
    updateMatrix: (posts) => api.put('/admin/authorizations/matrix', { posts }),
    resetMatrix: () => api.delete('/admin/authorizations/matrix'),
  },
  roles: {
    list:   () => api.get('/admin/roles'),
  },
  employmentLevels: {
    list: () => api.get('/admin/employment-levels'),
  },
  competencyLevels: {
    list: () => api.get('/admin/competency-levels'),
  },
  competencies: {
    list: () => api.get('/admin/competencies'),
    rstCodeOptions: () => api.get('/admin/competencies/rst-code-options'),
    updateRstCode: (competencyId, body) => api.patch(`/admin/competencies/${competencyId}/rst-code`, body),
  },
  labs: {
    list: async () => {
      const payload = await api.get('/admin/labs')
      if (Array.isArray(payload)) {
        return { laboratoires: payload, rst_regions: [] }
      }
      return {
        laboratoires: payload?.laboratoires || [],
        org_regions: payload?.org_regions || payload?.rst_regions || [],
        rst_regions: payload?.org_regions || payload?.rst_regions || [],
      }
    },
    listOrgRegions: () => api.get('/admin/labs/org-regions'),
    listRstRegions: () => api.get('/admin/labs/rst-regions'),
    get: (code) => api.get(`/admin/labs/${encodeURIComponent(code)}`),
    update: (code, body) => api.put(`/admin/labs/${encodeURIComponent(code)}`, body),
    create: (body) => api.post('/admin/labs', body),
    delete: (code) => api.delete(`/admin/labs/${encodeURIComponent(code)}`),
  },
  org: {
    listRegions: () => api.get('/admin/org/regions'),
    upsertRegion: (code, body) => api.put(`/admin/org/regions/${encodeURIComponent(code)}`, body),
    listAgences: () => api.get('/admin/org/agences'),
    upsertAgence: (code, body) => api.put(`/admin/org/agences/${encodeURIComponent(code)}`, body),
  },
}

export const rapportsValidationApi = {
  list: (params = {}) => api.get('/rapports/validation?' + new URLSearchParams(params)),
  updateStatus: (reportId, body) =>
    api.post(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/status`, body),
  sign: (reportId, body) =>
    api.post(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/signatures`, body),
  designateRedacteur: (reportId, body) =>
    api.put(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/redacteur`, body),
  rememberModel: (reportId, model) =>
    api.put(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/modele`, { model }),
  signataires: (reportId) =>
    api.get(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/signataires`),
  validate: (reportId, body) =>
    api.post(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/validate`, body),
  unlock: (reportId, body) =>
    api.post(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/unlock`, body),
  issue: (reportId, body) =>
    api.post(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/issue`, body),
  revisions: (reportId) =>
    api.get(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/revisions`),
  revision: (reportId, revisionNo) =>
    api.get(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/revisions/${encodeURIComponent(String(revisionNo))}`),
  diffRevisions: (reportId, leftNo, rightNo) =>
    api.get(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/revisions/${encodeURIComponent(String(leftNo))}/diff/${encodeURIComponent(String(rightNo))}`),
  refreshPreview: (reportId) =>
    api.post(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/preview`, {}),
  getDossierEmails: (reportId) =>
    api.get(`/rapports/validation/${encodeURIComponent(String(reportId || ''))}/dossier-emails`),
}

export const feuillesTerrainApi = {
  list:         (params = {}) => api.get('/feuilles-terrain?' + new URLSearchParams(params)),
  get:          (uid) => api.get(`/feuilles-terrain/${uid}`),
  create:       (data) => api.post('/feuilles-terrain', data),
  update:       (uid, data) => api.put(`/feuilles-terrain/${uid}`, data),
  allocateBusinessNumber: (uid) => api.post(`/feuilles-terrain/${uid}/numero-metier`, {}),
  updatePreparation: (uid, data) => api.put(`/feuilles-terrain/${uid}/preparation`, data),
  delete:       (uid) => api.delete(`/feuilles-terrain/${uid}`),
  createPoint:  (uid, data) => api.post(`/feuilles-terrain/${uid}/points`, data),
  updatePoint:  (uid, pointUid, data) => api.put(`/feuilles-terrain/${uid}/points/${pointUid}`, data),
  deletePoint:  (uid, pointUid) => api.delete(`/feuilles-terrain/${uid}/points/${pointUid}`),
  createCouche: (uid, pointUid, data) => api.post(`/feuilles-terrain/${uid}/points/${pointUid}/couches`, data),
  updateCouche: (uid, pointUid, coucheUid, data) => api.put(`/feuilles-terrain/${uid}/points/${pointUid}/couches/${coucheUid}`, data),
  deleteCouche: (uid, pointUid, coucheUid) => api.delete(`/feuilles-terrain/${uid}/points/${pointUid}/couches/${coucheUid}`),
  createPrelevementForCouche: (uid, pointUid, coucheUid, data) => api.post(`/feuilles-terrain/${uid}/points/${pointUid}/couches/${coucheUid}/prelevements`, data),
  updatePrelevement: (uid, prelevUid, data) => api.patch(`/feuilles-terrain/${uid}/prelevements/${prelevUid}`, data),
  deletePrelevement: (uid, prelevUid) => api.delete(`/feuilles-terrain/${uid}/prelevements/${prelevUid}`),
  getCustomValues: (champ) => api.get(`/feuilles-terrain/custom-values/${champ}`),
  getAllCustomValues: () => api.get('/feuilles-terrain/custom-values'),
  saveCustomValue: (champ, valeur) => api.post('/feuilles-terrain/custom-values', { champ, valeur }),
  deleteCustomValue: (champ, valeur) => api.delete(`/feuilles-terrain/custom-values/${encodeURIComponent(champ)}/${encodeURIComponent(valeur)}`),
  listEssaiPhotos: (essaiId) => api.get(`/photos/essai/${essaiId}/gallery`),
  uploadEssaiPhoto: (essaiId, file, affaire = '', options = {}) => {
    const form = new FormData()
    form.append('file', file)
    if (affaire) form.append('affaire', affaire)
    if (options?.coupe_code) form.append('coupe_code', String(options.coupe_code))
    if (options?.replace_stored_name) form.append('replace_stored_name', String(options.replace_stored_name))
    return api.postForm(`/photos/essai/${essaiId}`, form)
  },
  setPrimaryEssaiPhoto: (essaiId, storedName) => api.patch(`/photos/essai/${essaiId}/primary`, { stored_name: storedName }),
  deleteEssaiPhoto: (essaiId, storedName) => api.delete(`/photos/essai/${essaiId}/files/${encodeURIComponent(storedName)}`),
  listFeuillePhotos: (feuilleId) => api.get(`/photos/feuille/${feuilleId}/gallery`),
  uploadFeuillePhoto: (feuilleId, file, affaire = '', options = {}) => {
    const form = new FormData()
    form.append('file', file)
    if (affaire) form.append('affaire', affaire)
    if (options?.coupe_code) form.append('coupe_code', String(options.coupe_code))
    if (options?.point_code) form.append('point_code', String(options.point_code))
    if (options?.replace_stored_name) form.append('replace_stored_name', String(options.replace_stored_name))
    if (options?.make_primary != null) form.append('make_primary', String(Boolean(options.make_primary)))
    return api.postForm(`/photos/feuille/${feuilleId}`, form)
  },
  setPrimaryFeuillePhoto: (feuilleId, storedName) => api.patch(`/photos/feuille/${feuilleId}/primary`, { stored_name: storedName }),
  deleteFeuillePhoto: (feuilleId, storedName) => api.delete(`/photos/feuille/${feuilleId}/files/${encodeURIComponent(storedName)}`),
}

// ── Nivellements ──────────────────────────────────────────────────────────────
export const nivellementsApi = {
  get: (uid) => api.get(`/nivellements/${uid}`),
  list: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null).map(([k, v]) => [k, String(v)])
    ).toString()
    return api.get(`/nivellements${qs ? '?' + qs : ''}`)
  },
  create: (data) => api.post('/nivellements', data),
  update: (uid, data) => api.put(`/nivellements/${uid}`, data),
  ensureForIntervention: (interventionId) => api.post(`/nivellements/ensure-for-intervention/${interventionId}`),
  updateTerrainPoint: (uid, pointUid, data) => api.patch(`/nivellements/${uid}/terrain-points/${pointUid}`, data),
  delete: (uid) => api.delete(`/nivellements/${uid}`),
}

// ── Plans d'implantation ──────────────────────────────────────────────────────
export const plansImplantationApi = {
  get: (uid) => api.get(`/plans-implantation/${uid}`),
  list: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null).map(([k, v]) => [k, String(v)])
    ).toString()
    return api.get(`/plans-implantation${qs ? '?' + qs : ''}`)
  },
  create: (data) => api.post('/plans-implantation', data),
  update: (uid, data) => api.put(`/plans-implantation/${uid}`, data),
  updateCanvas: (uid, data) => api.put(`/plans-implantation/${uid}/canvas`, data),
  listImageFiles: (uid) => api.get(`/plans-implantation/${uid}/image-files`),
  listInterventionPoints: (uid, params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null).map(([k, v]) => [k, String(v)])
    ).toString()
    return api.get(`/plans-implantation/${uid}/intervention-points${qs ? '?' + qs : ''}`)
  },
  createInterventionPoint: (uid, data) => api.post(`/plans-implantation/${uid}/intervention-points`, data),
  searchPoints: (interventionId, code = '') =>
    api.get(`/plans-implantation/search-points?intervention_id=${interventionId}&code=${encodeURIComponent(code)}`),
  delete: (uid) => api.delete(`/plans-implantation/${uid}`),
}

export const ftpDocumentApi = {
  list: () => api.get('/referentiel-ftp/documents'),
  detail: (id) => api.get(`/referentiel-ftp/documents/${id}`),
  deposit: (file, fields = {}) => api.postForm('/referentiel-ftp/documents', buildImportFormData(file, fields)),
  fileUrl: (revisionId) => `/api/referentiel-ftp/revisions/${revisionId}/fichier`,
  prompt: (revisionId, familleCode = '') => {
    const query = familleCode ? `?famille_code=${encodeURIComponent(familleCode)}` : ''
    return api.get(`/referentiel-ftp/revisions/${revisionId}/prompt${query}`)
  },
  checkExtraction: (revisionId, resultat) => api.post(`/referentiel-ftp/revisions/${revisionId}/extraction/controle`, { resultat }),
  saveExtraction: (revisionId, resultat) => api.post(`/referentiel-ftp/revisions/${revisionId}/extraction`, { resultat }),
  extractions: (revisionId) => api.get(`/referentiel-ftp/revisions/${revisionId}/extractions`),
  families: () => api.get('/referentiel-ftp/familles'),
  parameters: () => api.get('/referentiel-ftp/parametres'),
  history: () => api.get('/referentiel-ftp/historique'),
  async original(revisionId) {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetch(`${BASE_URL}/referentiel-ftp/revisions/${revisionId}/fichier`, {
      headers,
      credentials: 'same-origin',
      redirect: 'manual',
    })
    if (isCloudflareAccessRedirect(res)) {
      redirectToCloudflareAccess()
      throw new Error('Session Cloudflare Access requise. Rechargez la page.')
    }
    if (!res.ok) {
      const error = await parseResponse(res).catch((parseError) => ({ detail: parseError.message || res.statusText }))
      throw apiFailure(error, res.status)
    }
    const type = res.headers.get('content-type') || ''
    if (type.includes('text/html') || type.includes('application/json')) {
      const error = await parseResponse(res).catch((parseError) => ({ detail: parseError.message || res.statusText }))
      throw apiFailure(error, res.status)
    }
    return res.blob()
  },
  products: () => api.get('/referentiel-ftp/produits'),
  product: (id) => api.get(`/referentiel-ftp/produits/${id}`),
  withdrawalPreview: (id) => api.get(`/referentiel-ftp/produits/${id}/retrait`),
  withdrawProduct: (id, motif) => api.post(`/referentiel-ftp/produits/${id}/retrait`, { motif }),
  prepareVersion: (id) => api.post(`/referentiel-ftp/produits/${id}/versions`, {}),
  beginCorrection: (id) => api.post(`/referentiel-ftp/produits/${id}/correction`, {}),
  abandonCorrection: (id) => api.post(`/referentiel-ftp/produits/${id}/correction/abandon`, {}),
  publishCorrection: (id, motif) => api.post(`/referentiel-ftp/produits/${id}/correction/publier`, { motif }),
  setAvailability: (id, suspendue, motif) => api.post(`/referentiel-ftp/produits/${id}/disponibilite`, { suspendue, motif }),
  organisations: () => api.get('/referentiel-ftp/organisations'),
  directory: () => api.get('/referentiel-ftp/annuaire'),
  searchFiches: (params) => api.get(`/referentiel-ftp/recherche${params ? `?${new URLSearchParams(params)}` : ''}`),
  libraryFacets: (params) => api.get(`/referentiel-ftp/bibliotheque/facettes?${new URLSearchParams(params)}`),
  libraryEntries: (params) => api.get(`/referentiel-ftp/bibliotheque/entrees?${new URLSearchParams(params)}`),
  organisation: (id) => api.get(`/referentiel-ftp/organisations/${id}`),
  createOrganisation: (body) => api.post('/referentiel-ftp/organisations', body),
  updateOrganisation: (id, body) => api.patch(`/referentiel-ftp/organisations/${id}`, body),
  addContact: (id, body) => api.post(`/referentiel-ftp/organisations/${id}/contacts`, body),
  site: (id) => api.get(`/referentiel-ftp/sites/${id}`),
  siteCatalogues: (id) => api.get(`/referentiel-ftp/sites/${id}/catalogues`),
  createSite: (body) => api.post('/referentiel-ftp/sites', body),
  addSiteOrganisation: (id, body) => api.post(`/referentiel-ftp/sites/${id}/organisations`, body),
  updateSite: (id, body) => api.patch(`/referentiel-ftp/sites/${id}`, body),
  updateSiteInformation: (id, informationId, body) => api.patch(`/referentiel-ftp/sites/${id}/informations/${informationId}`, body),
  changeSiteOrganisation: (id, body) => api.patch(`/referentiel-ftp/sites/${id}/organisations`, body),
  removeSiteOrganisation: (id, body) => api.post(`/referentiel-ftp/sites/${id}/organisations/retrait`, body),
  linkSiteProduct: (id, body) => api.post(`/referentiel-ftp/sites/${id}/produits`, body),
  addSiteInformation: (id, body) => api.post(`/referentiel-ftp/sites/${id}/informations`, body),
  depositLinkedDocument: (kind, id, file, fields) => api.postForm(`/referentiel-ftp/${kind}/${id}/documents`, buildImportFormData(file, fields)),
  revisions: (query = '') => api.get(`/referentiel-ftp/revisions-disponibles${query ? `?q=${encodeURIComponent(query)}` : ''}`),
  createLaboratory: (body) => api.post('/referentiel-ftp/laboratoires-externes', body),
  catalogue: (id) => api.get(`/referentiel-ftp/catalogues/${id}`),
  referenceDossier: (id) => api.get(`/referentiel-ftp/references/${id}/dossier`),
  productDossier: (id) => api.get(`/referentiel-ftp/produits/${id}/dossier`),
  recordSuivi: (body) => api.post('/referentiel-ftp/suivi-documentaire', body),
  updateCatalogue: (id, body) => api.patch(`/referentiel-ftp/catalogues/${id}`, body),
  createCatalogue: (body) => api.post('/referentiel-ftp/catalogues', body),
  addReference: (id, body) => api.post(`/referentiel-ftp/catalogues/${id}/references`, body),
  updateReference: (id, referenceId, body) => api.patch(`/referentiel-ftp/catalogues/${id}/references/${referenceId}`, body),
  attachReferenceFtp: (id, referenceId, produitId) => api.post(`/referentiel-ftp/catalogues/${id}/references/${referenceId}/ftp`, { produit_id: produitId }),
  detachReferenceFtp: (id, referenceId) => api.delete(`/referentiel-ftp/catalogues/${id}/references/${referenceId}/ftp`),
  previewCatalogueExcel: (id, file) => api.postForm(`/referentiel-ftp/catalogues/${id}/import/excel`, buildImportFormData(file)),
  previewCatalogueFile: (file) => api.postForm('/referentiel-ftp/catalogues/import/excel', buildImportFormData(file)),
  controlCatalogueImport: (id, resultat) => api.post(`/referentiel-ftp/catalogues/${id}/import/controle`, { resultat }),
  controlCatalogueFile: (resultat) => api.post('/referentiel-ftp/catalogues/import/controle', { resultat }),
  commitCatalogueImport: (id, body) => api.post(`/referentiel-ftp/catalogues/${id}/import`, body),
  beginCatalogueImport: (body) => api.post('/referentiel-ftp/catalogues/import', body),
  deleteCatalogue: (id) => api.delete(`/referentiel-ftp/catalogues/${id}`),
  cataloguePrompt: (revisionId) => api.get(`/referentiel-ftp/revisions/${revisionId}/prompt-catalogue`),
  linkDocument: (body) => api.post('/referentiel-ftp/liens-documentaires', body),
  addFamily: (body) => api.post('/referentiel-ftp/familles', body),
  addCategory: (body) => api.post('/referentiel-ftp/categories', body),
  addParameter: (body) => api.post('/referentiel-ftp/parametres', body),
  addSynonym: (code, body) => api.post(`/referentiel-ftp/parametres/${encodeURIComponent(code)}/synonymes`, body),
  addUnit: (code, body) => api.post(`/referentiel-ftp/parametres/${encodeURIComponent(code)}/unites`, body),
  deactivateParameter: (code) => api.post(`/referentiel-ftp/parametres/${encodeURIComponent(code)}/desactiver`, {}),
  verification: (revisionId, extractionId) => {
    const query = extractionId ? `?extraction_id=${encodeURIComponent(extractionId)}` : ''
    return api.get(`/referentiel-ftp/revisions/${revisionId}/verification${query}`)
  },
  saveVerification: (revisionId, body) => api.put(`/referentiel-ftp/revisions/${revisionId}/verification`, body),
  reinterpretVerification: (revisionId, body) => api.post(`/referentiel-ftp/revisions/${revisionId}/verification/reinterpretation`, body),
  createManualSheet: (designation) => api.post('/referentiel-ftp/fiches-manuelles', { designation }),
  productExploitation: (id) => api.get(`/referentiel-ftp/produits/${id}/exploitation`),
  recordUtilisation: (body) => api.post('/referentiel-ftp/utilisations', body),
  beginManualTranscription: (revisionId) => api.post(`/referentiel-ftp/revisions/${revisionId}/saisie-manuelle`, {}),
  deleteUnpublishedDraft: (revisionId) => api.delete(`/referentiel-ftp/revisions/${revisionId}/brouillon`),
  publishVerification: (revisionId, extractionId) => api.post(`/referentiel-ftp/revisions/${revisionId}/verification/publier`, { extraction_id: extractionId }),
}

export const atelierPlansApi = {
  list: () => api.get('/atelier/espaces'),
  create: (nom) => api.post('/atelier/espaces', { nom }),
  createAffaire: (affaireRstId, nom = '') => api.post('/atelier/espaces/affaire', {
    affaire_rst_id: affaireRstId,
    nom,
  }),
  open: (id) => api.get(`/atelier/espaces/${id}`),
  saveAs: (id, nom) => api.post(`/atelier/espaces/${id}/enregistrer-sous`, { nom }),
  createPlan: (id, nom) => api.post(`/atelier/espaces/${id}/plans`, { nom }),
  importImage: (id, file, nom, largeur, hauteur, media) => {
    const form = new FormData()
    form.append('file', file)
    form.append('nom', nom)
    form.append('largeur', String(largeur))
    form.append('hauteur', String(hauteur))
    form.append('media', media)
    return api.postForm(`/atelier/espaces/${id}/sources`, form)
  },
  importFromPlan: (id, storedPath, nom = '') => api.post(`/atelier/espaces/${id}/sources/from-plan`, {
    stored_path: storedPath,
    nom,
  }),
  addLayer: (planId, sourceId, nom) => api.post(`/atelier/plans/${planId}/calques`, { source_id: sourceId, nom }),
  renameSource: (id, nom) => api.post(`/atelier/sources/${id}/renommer`, { nom }),
  renameLayer: (id, nom) => api.post(`/atelier/calques/${id}/renommer`, { nom }),
  crop: (id, crop) => api.post(`/atelier/calques/${id}/recadrage`, { crop }),
  transform: (id, key, value) => api.post(`/atelier/calques/${id}/transformation`, { key, value }),
  resetTransform: (id) => api.post(`/atelier/calques/${id}/reinitialiser-transformation`, {}),
  display: (id, body) => api.post(`/atelier/calques/${id}/affichage`, body),
  referenceView: (planId, body) => api.put(`/atelier/plans/${planId}/reference`, body),
  calage: (planId, body) => api.post(`/atelier/plans/${planId}/calage`, body),
  removeCalage: (planId, calqueId) => api.post(`/atelier/plans/${planId}/supprimer-calage`, { calque_id: calqueId }),
  restore: (planId, body) => api.post(`/atelier/plans/${planId}/restaurer`, body),
  fix: (planId) => api.post(`/atelier/plans/${planId}/fixer`, {}),
  publish: (planId, description) => api.post(`/atelier/plans/${planId}/publier`, { description }),
  recover: (planId, confirm) => api.post(`/atelier/plans/${planId}/recuperer`, { confirm }),
  view: (planId, vue) => api.put(`/atelier/plans/${planId}/vue`, vue),
  setRepresentation: (sourceId, niveau) => api.post(`/atelier/sources/${sourceId}/representation`, { niveau }),
  setRepresentationBatch: (sourceIds, niveau) => api.post('/atelier/sources/representation-batch', { source_ids: sourceIds, niveau }),
  readPublication: (planId, revisionId) => api.get(`/atelier/plans/${planId}/publications/${revisionId}`),
  previewRestorePublication: (planId, revisionId, writeVersion = null) => api.get(`/atelier/plans/${planId}/publications/${revisionId}/restaurer${writeVersion == null ? '' : `?write_version=${encodeURIComponent(writeVersion)}`}`),
  restorePublication: (planId, revisionId, confirm = true, writeVersion = null) => api.post(`/atelier/plans/${planId}/publications/${revisionId}/restaurer`, { confirm, write_version: writeVersion }),
  planState: (planId) => api.get(`/atelier/plans/${planId}/etat`),
  deletePlan: (planId, confirm = true) => api.post(`/atelier/plans/${planId}/supprimer`, { confirm }),
  archivePlan: (planId, confirm = true) => api.post(`/atelier/plans/${planId}/archiver`, { confirm }),
  reactivatePlan: (planId, confirm = true) => api.post(`/atelier/plans/${planId}/reactiver`, { confirm }),
  previewGeneralRevision: (planId, revisionId) => api.get(`/atelier/plans/${planId}/revision-generale/${revisionId}`),
  changeGeneralRevision: (planId, revisionId, confirm = true, writeVersion = null) => api.post(`/atelier/plans/${planId}/revision-generale`, { revision_id: revisionId, confirm, write_version: writeVersion }),
  prepareGeneralRevision: (planId, revisionId) => api.post(`/atelier/plans/${planId}/revision-generale/preparer`, { revision_id: revisionId }),
  validatePreparedGeneralRevision: (planId, body) => api.post(`/atelier/plans/${planId}/revision-generale/valider`, body),
  exportProject: (espaceId) => api.get(`/atelier/espaces/${espaceId}/export`),
  exportProjectBlob: async (espaceId) => {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const res = await fetch(`${BASE_URL}/atelier/espaces/${espaceId}/export`, {
      method: 'GET',
      headers,
      credentials: 'same-origin',
      redirect: 'manual',
    })
    if (res.status === 401) {
      handleUnauthorized()
    }
    if (!res.ok) {
      const error = await parseResponse(res).catch((parseError) => ({ detail: parseError.message || res.statusText }))
      throw apiFailure(error, res.status)
    }
    return res.blob()
  },
  importProject: (document, renames) => api.post('/atelier/importer', { document, renames }),
  renameEspace: (espaceId, nom) => api.post(`/atelier/espaces/${espaceId}/renommer`, { nom }),
  deleteEspace: (espaceId, confirm = true) => api.post(`/atelier/espaces/${espaceId}/supprimer`, { confirm }),
  symboles: () => api.get('/atelier/symboles'),
  createRepere: (planId, body) => api.post(`/atelier/plans/${planId}/reperes`, body),
  updateRepere: (repereId, body) => api.post(`/atelier/reperes/${repereId}`, body),
  deleteRepere: (repereId, writeVersion, planId = null) => api.post(`/atelier/reperes/${repereId}/supprimer`, { write_version: writeVersion, plan_id: planId }),
  undoRepere: (espaceId, body) => api.post(`/atelier/espaces/${espaceId}/reperes/annuler`, body),
  redoRepere: (espaceId, body) => api.post(`/atelier/espaces/${espaceId}/reperes/retablir`, body),
  imageUrl: (id, niveau = 100) => {
    const query = Number(niveau) && Number(niveau) !== 100 ? `?niveau=${Number(niveau)}` : ''
    return fetchAuthorizedBlobUrl(`/api/atelier/sources/${id}/fichier${query}`)
  },
  history: () => api.get('/atelier/historique'),
}
