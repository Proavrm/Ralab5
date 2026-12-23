/** Helpers B2.1 : zoom des repères, cadrage avec rotation, session des plans libres. */

function localToWorld(point, layer) {
  const angle = (Number(layer.rotation) * Math.PI) / 180
  const scale = Number(layer.scale)
  return {
    x: Number(layer.x) + scale * (Math.cos(angle) * point.x - Math.sin(angle) * point.y),
    y: Number(layer.y) + scale * (Math.sin(angle) * point.x + Math.cos(angle) * point.y),
  }
}

function cropBox(layer, source) {
  if (layer?.crop) return layer.crop
  return { x: 0, y: 0, w: source?.largeur || 1, h: source?.hauteur || 1 }
}

export const LANDMARK_ZOOM_USUAL = 0.25
export const LANDMARK_ZOOM_MIN_FACTOR = 0.4

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

function smoothstep(value) {
  const t = clamp(value, 0, 1)
  return t * t * (3 - 2 * t)
}

/** Facteur d'affichage écran : 1 aux zooms usuels, réduction progressive en dessous. */
export function landmarkScreenFactor(zoom) {
  const z = Number(zoom) || 1
  if (z >= LANDMARK_ZOOM_USUAL) return 1
  return LANDMARK_ZOOM_MIN_FACTOR + (1 - LANDMARK_ZOOM_MIN_FACTOR) * smoothstep(z / LANDMARK_ZOOM_USUAL)
}

/** Échelle monde du glyphe. N'altère ni les coordonnées ni le style enregistré. */
export function landmarkWorldScale(zoom) {
  const z = Math.max(Number(zoom) || 1, 0.025)
  return landmarkScreenFactor(z) / z
}

export function landmarkHitRadiusPx(zoom) {
  return 14 * landmarkScreenFactor(zoom)
}

export function canConfirmLandmark({ nom, draft, editing, moving, selected }) {
  if (!String(nom || '').trim()) return false
  if (editing || moving) {
    if (moving && !draft) return false
    return Boolean(selected || editing)
  }
  return Boolean(draft)
}

export function rotatePoint(point, degrees) {
  const angle = (Number(degrees) * Math.PI) / 180
  return {
    x: Math.cos(angle) * point.x - Math.sin(angle) * point.y,
    y: Math.sin(angle) * point.x + Math.cos(angle) * point.y,
  }
}

export function layerWorldCorners(entry, source) {
  const crop = cropBox(entry, source)
  return [
    localToWorld({ x: crop.x, y: crop.y }, entry),
    localToWorld({ x: crop.x + crop.w, y: crop.y }, entry),
    localToWorld({ x: crop.x + crop.w, y: crop.y + crop.h }, entry),
    localToWorld({ x: crop.x, y: crop.y + crop.h }, entry),
  ]
}

export function fitViewKeepingRotation(corners, size, rotation) {
  if (!corners.length) {
    return { zoom: 1, cx: 0, cy: 0, rotation: Number(rotation) || 0 }
  }
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  corners.forEach((point) => {
    minX = Math.min(minX, point.x)
    minY = Math.min(minY, point.y)
    maxX = Math.max(maxX, point.x)
    maxY = Math.max(maxY, point.y)
  })
  const cx = (minX + maxX) / 2
  const cy = (minY + maxY) / 2
  const turned = corners.map((point) => rotatePoint({ x: point.x - cx, y: point.y - cy }, rotation))
  let tMinX = Infinity
  let tMinY = Infinity
  let tMaxX = -Infinity
  let tMaxY = -Infinity
  turned.forEach((point) => {
    tMinX = Math.min(tMinX, point.x)
    tMinY = Math.min(tMinY, point.y)
    tMaxX = Math.max(tMaxX, point.x)
    tMaxY = Math.max(tMaxY, point.y)
  })
  const spanX = Math.max(1, tMaxX - tMinX)
  const spanY = Math.max(1, tMaxY - tMinY)
  const zoom = Math.max(0.025, Math.min(15, Math.min(size.w / spanX, size.h / spanY) * 0.9))
  return { zoom, cx, cy, rotation: Number(rotation) || 0 }
}

export function zoomToHundred(vue) {
  return {
    zoom: 1,
    cx: Number(vue?.cx) || 0,
    cy: Number(vue?.cy) || 0,
    rotation: Number(vue?.rotation) || 0,
  }
}

export const SESSION_AFFAIRE_KEY = 'ralab5.atelier.session.affaire'
export const SESSION_LIBRE_KEY = 'ralab5.atelier.session.libre'
export const SESSION_LEGACY_KEY = 'ralab5.atelier.session'

export function contexteAtelier(pathname) {
  return String(pathname || '').startsWith('/atelier/libre') ? 'libre' : 'affaire'
}

export function sessionKeyFor(contexte) {
  return contexte === 'libre' ? SESSION_LIBRE_KEY : SESSION_AFFAIRE_KEY
}

export function libreSessionIds(session) {
  if (Array.isArray(session?.openLibreIds) && session.openLibreIds.length) {
    return session.openLibreIds.filter(Boolean)
  }
  return session?.espaceId ? [session.espaceId] : []
}

export function organisationPanneauReperes() {
  return {
    liste: { role: 'selection', actions: [] },
    detailSelection: {
      consultation: true,
      actions: ['Modifier', 'Déplacer', 'Supprimer'],
    },
    graphiquesEditables: ['creation', 'modification'],
  }
}

export function activationActionVue() {
  return {
    mode: 'pan',
    outil: 'Déplacer la vue',
    panneau: 'Vue',
    deplierPanneauDroit: true,
    clicSupplementaire: false,
  }
}

export function texteRestaurationPublication(preview, numero) {
  if (preview?.snapshot_spatial) {
    return (preview.consequences || []).join(' ')
  }
  return [
    `Le brouillon actuel sera remplacé par les calques, le calage et le référentiel enregistrés dans la révision ${numero}.`,
    'L’état spatial historique n’a pas été enregistré dans cette publication et ne peut donc pas être restauré.',
    'Les données spatiales actuelles seront conservées.',
    'Les publications existantes resteront inchangées.',
  ].join(' ')
}

export function libelleEtatPlan({ readingPublication, consultNumero, archive, restoreOrigin, lastPublication }) {
  if (readingPublication) return `Consultation — Révision ${consultNumero} — Lecture seule`
  if (archive) return 'Archivé — Lecture seule'
  const parts = []
  if (lastPublication != null) parts.push(`Dernière publication : Révision ${lastPublication}`)
  if (restoreOrigin != null) parts.push(`Brouillon restauré depuis : Révision ${restoreOrigin}`)
  return parts.join(' · ')
}

export function planEnLectureSeule({ readingPublication, archive }) {
  return Boolean(readingPublication || archive)
}

export function outilRepereAutorise({ lectureSeule, preparingAssociation }) {
  return !lectureSeule && !preparingAssociation
}

export function estReferenceGenerale(value) {
  return value === 'reference' || String(value || '').startsWith('ref:')
}

export function identifiantCalqueReferenceHerite(value) {
  const text = String(value || '')
  return text.startsWith('ref:') ? text.slice(4) : null
}

export function referenceCalagePersistable(value, inheritedIds = []) {
  if (estReferenceGenerale(value)) {
    return { reference_id: null, reference_plan_general: true }
  }
  const numeric = Number(value)
  if (inheritedIds.map(String).includes(String(value))) {
    return { reference_id: null, reference_plan_general: true }
  }
  if (!Number.isFinite(numeric)) {
    return { reference_id: null, reference_plan_general: true }
  }
  return { reference_id: numeric, reference_plan_general: false }
}

export function consultationExclusiveActive(consultRevision) {
  return Boolean(consultRevision)
}

export function peutQuitterConsultation({ readingPublication }) {
  return !readingPublication
}

export function abandonLandmarkState(selected) {
  if (!selected) {
    return { draft: null, editing: null, moving: false, nom: '', selected: null }
  }
  return {
    draft: null,
    editing: null,
    moving: false,
    nom: selected.nom || '',
    selected,
  }
}
