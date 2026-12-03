import { encodeAffine, layerMatrix } from './assemblyModel.js'
import { buildStorageImageUrl, normalizePlanImagePath } from '../planImagePaths.js'

export const AUTOSAVE_DELAY_MS = 8000

export function shouldAutosave(persistence, dirty, { signature = '', rejectedSignature = '' } = {}) {
  if (!persistence?.id || !dirty) return false
  if (['saving', 'conflict', 'expired'].includes(persistence.status)) return false
  return !(persistence.status === 'error' && signature && signature === rejectedSignature)
}

export function failureEvent(status, message = '') {
  if (status === 409) return { type: 'conflict', message: message || 'Conflit de modification.' }
  if (status === 401) return { type: 'expired', message: 'Session expirée.' }
  return { type: 'error', message: message || 'Erreur d’enregistrement.' }
}

export function statusText(persistence, dirty = false) {
  const saved = persistence?.savedAt ? ` · ${formatSavedAt(persistence.savedAt)}` : ''
  if (persistence?.status === 'saving') return 'Enregistrement en cours'
  if (persistence?.status === 'error') return persistence.error || 'Erreur d’enregistrement'
  if (persistence?.status === 'conflict') return 'Conflit de modification'
  if (persistence?.status === 'expired') return 'Session expirée'
  if (!persistence?.id) return 'Non enregistré'
  if (dirty || persistence.status === 'dirty') return 'Modifications non enregistrées'
  return `Enregistré${saved}`
}

export function formatSavedAt(value) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'medium' })
}

export function initialPersistence() {
  return {
    id: null,
    writeVersion: null,
    name: '',
    status: 'unsaved',
    savedAt: null,
    error: '',
    publications: [],
    referentielId: null,
    origineAValider: false,
    divergences: [],
  }
}

export function applySpatialResult(assembly, document) {
  const byKey = new Map((document?.layers || []).map((layer) => [layer.client_key, layer]))
  return {
    ...assembly,
    spatialEditIds: assembly.spatialEditIds || [],
    layers: (assembly.layers || []).map((layer) => {
      const stored = byKey.get(layer.id)
      if (!stored?.spatial) return layer
      return {
        ...layer,
        spatial: stored.spatial,
        transform: stored.spatial.statut === 'reprise'
          ? transformFrom(stored.matrix, stored.center_x, stored.center_y)
          : layer.transform,
      }
    }),
  }
}

export function persistenceReducer(state, event) {
  switch (event.type) {
    case 'reset':
      return initialPersistence()
    case 'edit':
      if (!state.id || state.status === 'conflict' || state.status === 'expired') return state
      if (state.status === 'saving') return state
      return { ...state, status: 'dirty', error: '' }
    case 'saving':
      return { ...state, status: 'saving', error: '' }
    case 'saved':
      return {
        ...state,
        id: event.id,
        writeVersion: event.writeVersion,
        name: event.name ?? state.name,
        savedAt: event.savedAt,
        status: event.dirty ? 'dirty' : 'saved',
        error: '',
      }
    case 'error':
      return { ...state, status: 'error', error: event.message || 'Erreur d’enregistrement' }
    case 'conflict':
      return { ...state, status: 'conflict', error: event.message || 'Conflit de modification' }
    case 'expired':
      return { ...state, status: 'expired', error: 'Session expirée' }
    default:
      return state
  }
}

export function assemblyDocument(assembly) {
  const calibration = assembly.calibration || assembly.calage?.calibration || null
  return {
    nom: assembly.representation?.label || '',
    referentiel_libelle: assembly.referential?.label || 'Référentiel de travail',
    layers: (assembly.layers || []).map((layer) => serializeLayer({
      ...layer,
      spatialEdit: (assembly.spatialEditIds || []).includes(layer.id),
    })),
    groups: (assembly.groups || []).map(serializeGroup),
    calages: (assembly.calages?.length ? assembly.calages : [assembly.calage]).filter(Boolean).map(serializeCalage),
    calibration: serializeCalibration(calibration),
  }
}

export function assemblyFromDocument(document) {
  const calibration = hydrateCalibration(document.calibration)
  const groups = (document.groups || []).map((group) => ({
    id: group.client_key,
    name: group.nom,
    visible: group.visible !== false,
    locked: Boolean(group.locked),
    transform: transformFrom(group.matrix, group.center_x, group.center_y),
  }))
  const layers = (document.layers || []).map((layer) => ({
    id: layer.client_key,
    documentKey: layer.source_path || layer.client_key,
    name: layer.nom,
    pageNumber: layer.page_number,
    kind: layer.kind,
    role: layer.role,
    visible: layer.visible !== false,
    opacity: layer.opacity,
    order: layer.ordre,
    groupId: layer.groupe_client_key || null,
    locked: Boolean(layer.locked),
    crop: layer.crop || null,
    src: layer.source_unavailable ? '' : buildStorageImageUrl(normalizePlanImagePath(layer.source_path)),
    sourceDocumentId: layer.document_id ?? null,
    sourceVersion: layer.document_version || '',
    demandeId: layer.demande_id ?? null,
    sourcePath: layer.source_path || '',
    sourceName: layer.source_name || layer.nom,
    sourceUnavailable: Boolean(layer.source_unavailable),
    contentWidth: Number(layer.largeur_native) || 0,
    contentHeight: Number(layer.hauteur_native) || 0,
    spatial: layer.spatial || null,
    transform: transformFrom(layer.matrix, layer.center_x, layer.center_y),
  }))
  const calages = (document.calages?.length ? document.calages : []).map((calage) => ({
    ...hydrateCalage(calage),
    calibration,
  }))
  const active = calages[0] || hydrateCalage({ client_key: 'calage-1' })
  const maxId = maxClientSeq([
    ...layers.map((layer) => layer.id),
    ...groups.map((group) => group.id),
    ...calages.map((calage) => calage.id),
    ...calages.flatMap((calage) => (calage.marks || []).map((mark) => mark.id)),
  ])
  return {
    seq: maxId,
    referential: { label: document.referentiel_libelle || 'Référentiel de travail', calibrated: false, unit: 'px' },
    representation: { label: document.nom || 'Assemblage', published: false },
    layers,
    groups,
    selection: { kind: 'none', ids: [] },
    calage: active,
    calages: calages.length ? calages : [active],
    activeCalageId: active.id,
    calibration,
    spatialEditIds: [],
  }
}

function maxClientSeq(values) {
  return values.reduce((max, value) => {
    const match = String(value || '').match(/(\d+)$/)
    return Math.max(max, match ? Number(match[1]) : 0)
  }, 0)
}

function serializeLayer(layer) {
  return {
    client_key: layer.id,
    nom: layer.name,
    role: layer.role,
    kind: layer.kind,
    ordre: layer.order,
    visible: layer.visible,
    opacity: layer.opacity,
    locked: layer.locked,
    groupe_client_key: layer.groupId || null,
    document_id: layer.sourceDocumentId ?? null,
    demande_id: layer.demandeId ?? null,
    document_version: layer.sourceVersion || '',
    page_number: layer.pageNumber,
    source_name: layer.sourceName || layer.name,
    source_path: layer.sourcePath || '',
    matrix: layerMatrix(layer.transform),
    center_x: Number(layer.transform?.cx) || 0,
    center_y: Number(layer.transform?.cy) || 0,
    crop: layer.crop || null,
    spatial_edit: Boolean(layer.spatialEdit),
  }
}

function serializeGroup(group) {
  return {
    client_key: group.id,
    nom: group.name,
    visible: group.visible,
    locked: group.locked,
    matrix: layerMatrix(group.transform),
    center_x: Number(group.transform?.cx) || 0,
    center_y: Number(group.transform?.cy) || 0,
  }
}

function serializeCalage(calage) {
  const report = calage.quality?.report || {}
  return {
    client_key: calage.id,
    reference_client_key: calage.referenceLayerId || null,
    mobile_kind: calage.mobileKind || 'layer',
    mobile_client_key: calage.mobileId || null,
    methode: calage.method || 'similitude',
    etat: calage.quality?.state || 'non_evaluee',
    tolerance: calage.quality?.tolerance ?? null,
    validated: Boolean(calage.quality?.validated),
    demonstrative: Boolean(calage.quality?.demonstrative),
    adjustment: report.adjustment || null,
    note: report.note || '',
    warning: report.warning || '',
    report: {
      rms_calcul: report.rmsCalcul ?? null,
      max_calcul: report.maxCalcul ?? null,
      rms_controle: report.rmsControl ?? null,
      max_controle: report.maxControl ?? null,
    },
    unite: 'px',
    marks: (calage.marks || []).map((mark) => ({
      client_key: mark.id,
      label: mark.label,
      source_client_key: mark.sourceLayerId || null,
      source_x: mark.sourceX,
      source_y: mark.sourceY,
      target_x: mark.targetX,
      target_y: mark.targetY,
      target_origin: mark.targetOrigin || 'saisie',
      target_client_key: mark.targetLayerId || null,
      target_native_x: mark.targetNativeX,
      target_native_y: mark.targetNativeY,
      referential_label: mark.referentialLabel || '',
      role: mark.role,
      active: mark.active,
      obsolete: mark.obsolete,
      obsolete_reason: mark.obsoleteReason || '',
      residual: mark.residual,
    })),
  }
}

function serializeCalibration(calibration) {
  if (!calibration?.factor) return null
  return {
    factor: calibration.factor,
    ax: calibration.ax,
    ay: calibration.ay,
    bx: calibration.bx,
    by: calibration.by,
    graphic_distance: calibration.graphicDistance,
    real_distance: calibration.realDistance,
    origin: calibration.origin || '',
    directional_caution: Boolean(calibration.directionalCaution),
    check: calibration.check ? {
      graphic_distance: calibration.check.graphicDistance,
      predicted_meters: calibration.check.predictedMeters,
      expected_meters: calibration.check.expectedMeters,
      delta_meters: calibration.check.deltaMeters,
    } : null,
  }
}

function hydrateCalibration(calibration) {
  if (!calibration) return null
  return {
    ax: calibration.ax,
    ay: calibration.ay,
    bx: calibration.bx,
    by: calibration.by,
    graphicDistance: calibration.graphic_distance,
    realDistance: calibration.real_distance,
    origin: calibration.origin || '',
    factor: calibration.factor,
    reliable: true,
    directionalCaution: Boolean(calibration.directional_caution),
    check: calibration.check ? {
      graphicDistance: calibration.check.graphic_distance,
      predictedMeters: calibration.check.predicted_meters,
      expectedMeters: calibration.check.expected_meters,
      deltaMeters: calibration.check.delta_meters,
    } : null,
  }
}

function hydrateCalage(calage) {
  return {
    id: calage.client_key,
    referenceLayerId: calage.reference_client_key || null,
    mobileKind: calage.mobile_kind || 'layer',
    mobileId: calage.mobile_client_key || null,
    method: calage.methode || 'similitude',
    marks: (calage.marks || []).map((mark) => ({
      id: mark.client_key,
      label: mark.label,
      sourceLayerId: mark.source_client_key,
      sourceX: mark.source_x,
      sourceY: mark.source_y,
      targetX: mark.target_x,
      targetY: mark.target_y,
      targetOrigin: mark.target_origin,
      targetLayerId: mark.target_client_key,
      targetNativeX: mark.target_native_x,
      targetNativeY: mark.target_native_y,
      referentialLabel: mark.referential_label || '',
      role: mark.role,
      active: mark.active,
      obsolete: mark.obsolete,
      obsoleteReason: mark.obsolete_reason || '',
      residual: mark.residual,
    })),
    preview: null,
    quality: {
      state: calage.etat || 'non_evaluee',
      tolerance: calage.tolerance ?? null,
      validated: Boolean(calage.validated),
      demonstrative: Boolean(calage.demonstrative),
      report: calage.etat && calage.etat !== 'non_evaluee' ? {
        adjustment: calage.adjustment,
        demonstrative: Boolean(calage.demonstrative),
        note: calage.note || '',
        warning: calage.warning || '',
        unit: calage.unite || 'px',
        rmsCalcul: calage.rms_calcul,
        maxCalcul: calage.max_calcul,
        rmsControl: calage.rms_controle,
        maxControl: calage.max_controle,
        used: (calage.marks || []).filter((mark) => mark.role !== 'controle').length,
        control: (calage.marks || []).filter((mark) => mark.role === 'controle').length,
        marks: (calage.marks || []).map((mark) => ({
          id: mark.client_key,
          role: mark.role,
          used: mark.active !== false,
          dx: mark.residual?.dx,
          dy: mark.residual?.dy,
          distance: mark.residual?.distance,
        })),
      } : null,
    },
    calibration: null,
  }
}

function transformFrom(matrix, centerX, centerY) {
  return encodeAffine(matrix, { cx: Number(centerX) || 0, cy: Number(centerY) || 0 }) || {
    tx: 0, ty: 0, rotation: 0, scale: 1, cx: Number(centerX) || 0, cy: Number(centerY) || 0,
  }
}
