import { api, feuillesTerrainApi } from '@/services/api'
import { buildScEssaiRoute } from '@/lib/essaiValidation'
import { getTerrainEssaiConfig, getTerrainEssaiRoute } from '@/lib/terrainEssaiConfigs'
import {
  isUnsavedFeuilleUid,
  officialTerrainFeuilleReference,
  parsePositiveId,
  terrainSavePlan,
} from '@/lib/terrainFeuilleIdentity'

export {
  isUnsavedFeuilleUid,
  officialTerrainFeuilleReference,
  parsePositiveId,
  terrainSavePlan,
}

export const FEUILLE_TERRAIN_ESSAI_CODES = new Set(['DE', 'SC', 'SO', 'PMT', 'PL', 'PLD', 'WES', 'VC', 'DF', 'FWD'])
export const PORTANCE_SHEET_CODES = new Set(['PL', 'PLD', 'WES'])

export function isFeuilleTerrainEssaiCode(code) {
  return FEUILLE_TERRAIN_ESSAI_CODES.has(String(code || '').trim().toUpperCase())
}

export function isPortanceSheetCode(code) {
  return PORTANCE_SHEET_CODES.has(String(code || '').trim().toUpperCase())
}

export function interventionIdFromEssai(essai) {
  const raw = essai?.intervention_id || essai?.intervention_reelle_id
  const parsed = Number.parseInt(String(raw ?? ''), 10)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null
}

export function isGenericTerrainEssaiCode(code) {
  return Boolean(getTerrainEssaiConfig(code))
}

export function buildGenericTerrainEssaiOpenPath({
  interventionId,
  code,
  interventionRef = '',
  demandeRef = '',
  campagneRef = '',
  site = '',
  zone = '',
  operateur = '',
  dateFeuille = '',
  returnTo = '',
}) {
  const params = new URLSearchParams()
  params.set('essai_id', `int-${interventionId}`)
  if (interventionRef) params.set('intervention_ref', interventionRef)
  if (demandeRef) params.set('demande_ref', demandeRef)
  if (campagneRef) params.set('campagne_ref', campagneRef)
  if (site) params.set('site', site)
  if (zone) params.set('zone', zone)
  if (operateur) params.set('operator', operateur)
  if (dateFeuille) params.set('test_date', dateFeuille)
  if (returnTo) params.set('return_to', returnTo)
  return `${getTerrainEssaiRoute(code)}?${params.toString()}`
}

export function buildTerrainFeuilleOpenPath(feuilleUid, code) {
  const feuilleId = String(feuilleUid)
  const normalizedCode = String(code || '').trim().toUpperCase()

  if (normalizedCode === 'DE') {
    return `/modeles/de/${encodeURIComponent(feuilleId)}`
  }
  if (normalizedCode === 'PLD') {
    return `/modeles/pld/${encodeURIComponent(feuilleId)}`
  }
  if (normalizedCode === 'WES') {
    return `/modeles/wes/${encodeURIComponent(feuilleId)}`
  }
  if (normalizedCode === 'PL') {
    return `/modeles/pl/${encodeURIComponent(feuilleId)}`
  }
  if (normalizedCode === 'DF') {
    return `/modeles/df/${encodeURIComponent(feuilleId)}`
  }
  if (normalizedCode === 'FWD') {
    return `/modeles/fwd/${encodeURIComponent(feuilleId)}`
  }
  if (normalizedCode === 'PMT') {
    return `/modeles/pmt/${encodeURIComponent(feuilleId)}`
  }
  if (normalizedCode === 'SC') {
    return buildScEssaiRoute(feuilleId, '', true)
  }
  if (normalizedCode === 'SO') {
    return `/feuilles-terrain/${encodeURIComponent(feuilleId)}?edit=1`
  }
  if (normalizedCode === 'VC') {
    return `/feuilles-terrain/vc/${encodeURIComponent(feuilleId)}`
  }
  return `/feuilles-terrain/${encodeURIComponent(feuilleId)}`
}

export function findLinkedFeuilleTerrainByCode(feuilles = [], code) {
  const normalized = String(code || '').trim().toUpperCase()
  return feuilles.find(
    (item) => String(item?.code_feuille || '').trim().toUpperCase() === normalized,
  ) || null
}

export async function findLinkedTerrainFeuille(interventionId, code) {
  const normalized = String(code || '').trim().toUpperCase()
  const id = Number.parseInt(String(interventionId ?? ''), 10)
  if (!Number.isInteger(id) || id <= 0 || !normalized) return null
  const chain = await api.get(`/interventions/${id}/linked-chain`)
  return findLinkedFeuilleTerrainByCode(chain?.feuilles_terrain, normalized)
}

export async function persistTerrainFeuille({
  uid,
  interventionId,
  code,
  label = '',
  payload,
  dateFeuille = '',
  operateur = '',
  observations,
}) {
  const plan = terrainSavePlan({ uid, interventionId })
  if (plan === 'refuse') {
    throw new Error('Cette feuille n’est pas liée à une intervention. L’enregistrement ne crée rien.')
  }

  let targetUid = String(uid || '').trim()
  let created = null
  if (plan === 'create') {
    created = await createTerrainFeuilleForIntervention({
      interventionId: parsePositiveId(interventionId),
      code,
      label,
      dateFeuille,
      operateur,
    })
    targetUid = String(created.feuilleUid)
  }

  const body = {
    payload,
    date_feuille: dateFeuille,
    operateur,
  }
  if (observations !== undefined) body.observations = observations
  const saved = await feuillesTerrainApi.update(targetUid, body)
  return {
    feuilleUid: targetUid,
    openPath: buildTerrainFeuilleOpenPath(targetUid, code),
    created: Boolean(created),
    reference: String(saved?.reference || created?.created?.reference || '').trim(),
    saved,
  }
}

export async function createTerrainFeuilleForIntervention({
  interventionId,
  code,
  label = '',
  dateFeuille = '',
  operateur = '',
  creation = null,
}) {
  const normalizedCode = String(code || '').trim().toUpperCase()
  if (!normalizedCode) {
    throw new Error('Le code de la méthode est requis.')
  }

  const body = {
    intervention_id: Number(interventionId),
    code_feuille: normalizedCode,
    label,
    date_feuille: dateFeuille,
    operateur,
  }
  if (creation && typeof creation === 'object') body.creation = creation

  const created = await feuillesTerrainApi.create(body)

  const feuilleUid = created?.uid ?? created?.id
  if (!feuilleUid) {
    throw new Error('Feuille terrain créée sans identifiant.')
  }

  return {
    feuilleUid,
    openPath: buildTerrainFeuilleOpenPath(feuilleUid, normalizedCode),
    created,
  }
}
