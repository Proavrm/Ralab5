/** Brouillon de recette. Aucune écriture des objets graphiques sources. */

import { compositionPreparationAllowed, physicalFrameOnly } from './compositionReadiness.js'
import { pmtAnnexeProfile } from './pmtAnnexeProfiles.js'
import { resolvePrintProperties } from './restitutionGraphic.js'
import { composeLegend } from './restitutionLegend.js'
import {
  centerOnBounds,
  clippedMark,
  factorStep,
  fitBounds,
  fitPoints,
  frameWithFactor,
  moveCenter,
  outsideFrame,
} from './restitutionProjection.js'

let sequence = 1

export function createCompositionSession(context) {
  const view = createView(context, 1, 'Vue 1', context.pointIds || [])
  return {
    temporaire: true,
    enregistre: false,
    feuilleId: context.feuilleId,
    affaireId: context.affaireId ?? null,
    interventionReference: context.interventionReference || '',
    representationId: context.representationId,
    revisionId: context.revisionId,
    referentielId: context.referentielId ?? null,
    vues: [view],
    activeId: view.vue_id,
  }
}

export function canOpenComposition(snapshotStatus, { viewMode, feuilleId, revisionId } = {}) {
  return viewMode === 'revision' && Boolean(feuilleId) && Boolean(revisionId) && compositionPreparationAllowed(snapshotStatus)
}

export function activeView(session) {
  if (!session) return null
  return session.vues.find((view) => view.vue_id === session.activeId) || session.vues[0] || null
}

export function samePublication(session, revisionId) {
  return Boolean(session) && Number(session.revisionId) === Number(revisionId)
}

export function selectCompositionView(session, vueId) {
  if (!session.vues.some((view) => view.vue_id === vueId)) return session
  return { ...session, activeId: vueId }
}

export function addCompositionView(session, context) {
  const ordre = session.vues.length + 1
  const view = createView(context, ordre, `Vue ${ordre}`, [])
  return { ...session, vues: [...session.vues, view], activeId: view.vue_id }
}

export function duplicateCompositionView(session) {
  const source = activeView(session)
  if (!source) return session
  const view = {
    ...source,
    vue_id: nextId(),
    ordre: session.vues.length + 1,
    nom: `Copie de ${source.nom}`,
    pointIds: source.pointIds.slice(),
    frame: cloneFrame(source.frame),
    cadrage_initial: cloneFrame(source.cadrage_initial),
  }
  return { ...session, vues: [...session.vues, view], activeId: view.vue_id }
}

export function renameCompositionView(session, nom) {
  const text = String(nom || '').trim()
  if (!text) return session
  return updateActive(session, (view) => ({ ...view, nom: text }))
}

export function moveCompositionView(session, direction) {
  const views = session.vues.slice().sort((left, right) => left.ordre - right.ordre)
  const index = views.findIndex((view) => view.vue_id === session.activeId)
  const target = index + direction
  if (index < 0 || target < 0 || target >= views.length) return session
  const reordered = views.slice()
  const [item] = reordered.splice(index, 1)
  reordered.splice(target, 0, item)
  return { ...session, vues: reordered.map((view, position) => ({ ...view, ordre: position + 1 })) }
}

export function deleteCompositionView(session) {
  if (session.vues.length < 2) return session
  const vues = session.vues.filter((view) => view.vue_id !== session.activeId)
    .sort((left, right) => left.ordre - right.ordre)
    .map((view, position) => ({ ...view, ordre: position + 1 }))
  return { ...session, vues, activeId: vues[0].vue_id }
}

export function toggleCompositionPoint(session, pointId) {
  return updateActive(session, (view) => {
    const has = view.pointIds.includes(pointId)
    return { ...view, pointIds: has ? view.pointIds.filter((id) => id !== pointId) : [...view.pointIds, pointId] }
  })
}

export function setCompositionOrientation(session, orientation) {
  const profile = pmtAnnexeProfile(orientation)
  if (!profile) return session
  return updateActive(session, (view) => ({
    ...view,
    orientation,
    profil_id: profile.profil_id,
    profil_version: profile.profil_version,
    zone_nominale_mm: profile.zone_composition_mm,
    frame: {
      ...view.frame,
      centre_referentiel: { ...view.frame.centre_referentiel },
      largeur_mm: profile.zone_composition_mm.largeur,
      hauteur_mm: profile.zone_composition_mm.hauteur,
    },
  }))
}

export function setCompositionRotation(session, degrees) {
  const rotation = Number(degrees)
  if (!Number.isFinite(rotation) || rotation < -180 || rotation > 180) return session
  return updateActive(session, (view) => ({
    ...view,
    frame: { ...cloneFrame(view.frame), rotation_presentation_deg: rotation },
  }))
}

export function dragCompositionPlan(session, pointerDelta) {
  return updateActive(session, (view) => ({
    ...view,
    frame: moveCenter(view.frame, { x: -pointerDelta.x, y: -pointerDelta.y }),
  }))
}

export function centerComposition(session, bounds) {
  if (!bounds) return session
  return updateActive(session, (view) => ({ ...view, frame: centerOnBounds(view.frame, bounds) }))
}

export function fitCompositionPlan(session, bounds) {
  return replaceFit(session, bounds)
}

export function fitCompositionPoints(session, points) {
  const selected = selectedPoints(activeView(session), points)
  if (selected.length === 0) return session
  const next = fitPoints(activeView(session).frame, selected, 0)
  if (!next) return session
  return commitFit(session, next)
}

export function stepCompositionZoom(session, direction, coarse = false) {
  return updateActive(session, (view) => {
    const next = factorStep(view.facteur_base, view.facteur_pas, direction, coarse)
    return {
      ...view,
      facteur_pas: next.steps,
      frame: frameWithFactor(view.frame, next.facteur),
    }
  })
}

export function setCompositionZoom(session, facteur) {
  const value = Number(facteur)
  if (!(value > 0) || !Number.isFinite(value)) return session
  return updateActive(session, (view) => ({
    ...view,
    facteur_base: value,
    facteur_pas: 0,
    frame: frameWithFactor(view.frame, value),
  }))
}

export function resetCompositionFraming(session) {
  return updateActive(session, (view) => ({
    ...view,
    frame: cloneFrame(view.cadrage_initial),
    facteur_base: view.cadrage_initial.facteur_projection,
    facteur_pas: 0,
  }))
}

export function inspectComposition(view, points) {
  const selected = selectedPoints(view, points)
  const outside = []
  const clippedSymbols = []
  const clippedLabels = []
  for (const point of selected) {
    if (outsideFrame(point, view.frame)) {
      outside.push(point.id)
      continue
    }
    const physical = clipPhysical(point)
    const label = pointLabel(point)
    if (clippedMark(point, physical, view.frame, '')) clippedSymbols.push(point.id)
    if (label && clippedMark(point, physical, view.frame, label)) clippedLabels.push(point.id)
  }
  const legend = composeLegend({
    points: selected,
    zone: view.zone_effective_mm || view.zone_nominale_mm,
    legende: pmtAnnexeProfile(view.orientation).legende,
  })
  return {
    total: selected.length,
    inside: selected.length - outside.length,
    outside,
    clippedSymbols,
    clippedLabels,
    legend,
    frameKept: physicalFrameOnly(view.frame),
  }
}

function createView(context, ordre, nom, pointIds) {
  const profile = pmtAnnexeProfile('portrait')
  const zone = profile.zone_composition_mm
  const initial = {
    centre_referentiel: boundsCenter(context.bounds),
    facteur_projection: 1,
    rotation_presentation_deg: 0,
    largeur_mm: zone.largeur,
    hauteur_mm: zone.hauteur,
  }
  const fitted = context.bounds ? fitBounds(initial, context.bounds, 0) : null
  const frame = cloneFrame(fitted || initial)
  return {
    vue_id: nextId(),
    ordre,
    nom,
    orientation: 'portrait',
    profil_id: profile.profil_id,
    profil_version: profile.profil_version,
    profil_famille: profile.profil_famille,
    zone_nominale_mm: zone,
    zone_effective_mm: null,
    zone_source: 'nominale_provisoire',
    pointIds: pointIds.slice(),
    frame,
    cadrage_initial: cloneFrame(frame),
    facteur_base: frame.facteur_projection,
    facteur_pas: 0,
  }
}

function replaceFit(session, bounds) {
  const view = activeView(session)
  if (!view || !bounds) return session
  const next = fitBounds(view.frame, bounds, 0)
  if (!next) return session
  return commitFit(session, next)
}

function commitFit(session, frame) {
  return updateActive(session, (view) => ({
    ...view,
    frame: cloneFrame(frame),
    facteur_base: frame.facteur_projection,
    facteur_pas: 0,
  }))
}

function selectedPoints(view, points) {
  if (!view) return []
  const ids = new Set(view.pointIds)
  return (points || []).filter((point) => ids.has(point.id))
}

function updateActive(session, change) {
  return {
    ...session,
    vues: session.vues.map((view) => (view.vue_id === session.activeId ? change(view) : view)),
  }
}

function cloneFrame(frame) {
  return {
    ...frame,
    centre_referentiel: { ...frame.centre_referentiel },
  }
}

function boundsCenter(bounds) {
  if (!bounds) return { x: 0, y: 0 }
  return { x: (bounds.minX + bounds.maxX) / 2, y: (bounds.minY + bounds.maxY) / 2 }
}

function clipPhysical(point) {
  const physical = resolvePrintProperties(point)
  return {
    taille_mm: physical.taille_mm,
    decalage_mm: physical.decalage_mm,
    texte_pt: physical.texte_pt,
    position: physical.position,
  }
}

function pointLabel(point) {
  return String(point.identification_metier || point.identification || '').trim()
}

function nextId() {
  sequence += 1
  return sequence
}
