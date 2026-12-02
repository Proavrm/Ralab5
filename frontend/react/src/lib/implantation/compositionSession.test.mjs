import assert from 'node:assert/strict'
import test from 'node:test'
import {
  activeView,
  addCompositionView,
  canOpenComposition,
  createCompositionSession,
  deleteCompositionView,
  dragCompositionPlan,
  duplicateCompositionView,
  fitCompositionPoints,
  inspectComposition,
  moveCompositionView,
  renameCompositionView,
  resetCompositionFraming,
  setCompositionOrientation,
  setCompositionZoom,
  stepCompositionZoom,
  toggleCompositionPoint,
} from './compositionSession.js'

const bounds = { minX: 0, minY: 0, maxX: 100, maxY: 50 }
const context = {
  feuilleId: 9,
  affaireId: 3,
  interventionReference: '2026-RA-008',
  representationId: 2,
  revisionId: 6,
  referentielId: 1,
  bounds,
  pointIds: [4],
}

test('la composition provisoire ne s’ouvre que sur le snapshot synchronisé', () => {
  const ready = { availability: 'ready', requestedRevisionId: 6, loadedRevisionId: 6 }
  assert.equal(canOpenComposition(ready, { viewMode: 'revision', feuilleId: 9, revisionId: 6 }), true)
  assert.equal(canOpenComposition({ ...ready, availability: 'loading', loadedRevisionId: null }, { viewMode: 'revision', feuilleId: 9, revisionId: 6 }), false)
  assert.equal(canOpenComposition(ready, { viewMode: 'general', feuilleId: 9, revisionId: 6 }), false)
})

test('le déplacement du plan ne modifie ni le point ni le zoom de consultation', () => {
  const point = { id: 4, x: 10, y: 20, identification: 'PMT-RA008-P01' }
  const session = createCompositionSession(context)
  const before = { ...point }
  const moved = dragCompositionPlan(session, { x: 5, y: -2 })
  assert.deepEqual(point, before)
  assert.equal(activeView(moved).frame.centre_referentiel.x, activeView(session).frame.centre_referentiel.x - 5)
  assert.equal(activeView(moved).frame.zoomPercent, undefined)
  assert.equal(inspectComposition(activeView(moved), [point]).frameKept, true)
})

test('le zoom de restitution est réversible et distinct du cadrage initial', () => {
  const session = createCompositionSession(context)
  const base = activeView(session).frame.facteur_projection
  const forward = stepCompositionZoom(session, 1)
  const back = stepCompositionZoom(forward, -1)
  assert.equal(activeView(back).frame.facteur_projection, base)
  const typed = setCompositionZoom(session, base * 2)
  assert.equal(activeView(typed).frame.facteur_projection, base * 2)
  const restored = resetCompositionFraming(typed)
  assert.equal(activeView(restored).frame.facteur_projection, base)
})

test('les vues se dupliquent sans recopier les points métier', () => {
  const session = createCompositionSession(context)
  const copy = duplicateCompositionView(session)
  assert.equal(copy.vues.length, 2)
  assert.notEqual(copy.vues[1].vue_id, copy.vues[0].vue_id)
  assert.deepEqual(copy.vues[1].pointIds, [4])
  assert.notEqual(copy.vues[1].pointIds, copy.vues[0].pointIds)
  const toggled = toggleCompositionPoint(selectCopy(copy), 4)
  assert.deepEqual(activeView(toggled).pointIds, [])
  assert.deepEqual(toggled.vues[0].pointIds, [4])
  const renamed = renameCompositionView(copy, 'Détail nord')
  const moved = moveCompositionView(selectCopy(renamed), -1)
  assert.equal(moved.vues.find((view) => view.nom === 'Détail nord').ordre, 1)
  const added = addCompositionView(session, context)
  assert.equal(deleteCompositionView(added).vues.length, 1)
  assert.equal(deleteCompositionView(session), session)
})

test('l’orientation change le cadre nominal sans déduire les réservations', () => {
  const session = setCompositionOrientation(createCompositionSession(context), 'paysage')
  const view = activeView(session)
  assert.equal(view.profil_id, 'pmt.annexe.paysage')
  assert.equal(view.zone_source, 'nominale_provisoire')
  assert.equal(view.zone_effective_mm, null)
  assert.equal(view.frame.largeur_mm, 269.67)
  assert.equal(view.frame.hauteur_mm, 116.42)
  assert.notEqual(view.frame.largeur_mm, 297 - 13.4 - 13.4)
})

test('les points hors cadre et les libellés coupés sont signalés sans être déplacés', () => {
  const session = createCompositionSession({ ...context, bounds: null, pointIds: [1, 2] })
  const narrow = setCompositionZoom(session, 100)
  const points = [
    { id: 1, x: 0, y: 0, identification: 'A', symbole: 'cercle', couleur: '#003170', etat: 'previsionnel' },
    { id: 2, x: 5000, y: 20, identification_metier: 'PMT-RA008-P02', symbole: 'cercle', couleur: '#003170', etat: 'previsionnel' },
  ]
  const before = points.map((point) => ({ ...point }))
  const report = inspectComposition(activeView(narrow), points)
  assert.deepEqual(report.outside, [2])
  assert.equal(report.inside, 1)
  assert.deepEqual(points, before)
  const fitted = fitCompositionPoints(narrow, points)
  assert.notEqual(activeView(fitted).frame.facteur_projection, activeView(narrow).frame.facteur_projection)
  assert.deepEqual(points, before)
})

function selectCopy(session) {
  return { ...session, activeId: session.vues[1].vue_id }
}
