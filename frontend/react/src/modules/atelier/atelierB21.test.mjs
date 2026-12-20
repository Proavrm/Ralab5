import assert from 'node:assert/strict'
import test from 'node:test'
import {
  abandonLandmarkState,
  canConfirmLandmark,
  fitViewKeepingRotation,
  landmarkScreenFactor,
  landmarkWorldScale,
  layerWorldCorners,
  libreSessionIds,
  contexteAtelier,
  sessionKeyFor,
  zoomToHundred,
} from './atelierB21.js'

test('le bouton de confirmation exige identification et position', () => {
  assert.equal(canConfirmLandmark({ nom: '', draft: { x: 1, y: 1 } }), false)
  assert.equal(canConfirmLandmark({ nom: 'R1', draft: null }), false)
  assert.equal(canConfirmLandmark({ nom: 'R1', draft: { x: 1, y: 1 } }), true)
  assert.equal(canConfirmLandmark({ nom: 'R1', editing: { id: 1 }, selected: { id: 1 } }), true)
  assert.equal(canConfirmLandmark({ nom: 'R1', moving: true, selected: { id: 1 }, draft: null }), false)
})

test('l abandon d un provisoire restaure le dernier etat enregistre', () => {
  const selected = { id: 3, nom: 'R3', x: 4, y: 5 }
  assert.deepEqual(abandonLandmarkState(selected), {
    draft: null,
    editing: null,
    moving: false,
    nom: 'R3',
    selected,
  })
  assert.equal(abandonLandmarkState(null).nom, '')
})

test('la taille ecran des reperes reste constante au zoom usuel et diminue progressivement ensuite', () => {
  assert.equal(landmarkScreenFactor(1), 1)
  assert.equal(landmarkScreenFactor(0.25), 1)
  const mid = landmarkScreenFactor(0.12)
  const low = landmarkScreenFactor(0.025)
  assert.ok(mid < 1 && mid > low)
  assert.ok(low >= 0.4)
  assert.ok(landmarkWorldScale(1) === 1)
  assert.ok(landmarkWorldScale(0.025) < 1 / 0.025)
})

test('le cadrage conserve la rotation et tient compte de l emprise tournee', () => {
  const corners = [
    { x: 0, y: 0 },
    { x: 100, y: 0 },
    { x: 100, y: 40 },
    { x: 0, y: 40 },
  ]
  const fitted = fitViewKeepingRotation(corners, { w: 800, h: 600 }, 90)
  assert.equal(fitted.rotation, 90)
  assert.equal(fitted.cx, 50)
  assert.equal(fitted.cy, 20)
  const flat = fitViewKeepingRotation(corners, { w: 800, h: 600 }, 0)
  assert.notEqual(fitted.zoom, flat.zoom)
})

test('la vue a 100 pour cent conserve centre et rotation', () => {
  assert.deepEqual(zoomToHundred({ zoom: 0.2, cx: 12, cy: -4, rotation: 33 }), {
    zoom: 1,
    cx: 12,
    cy: -4,
    rotation: 33,
  })
})

test('la session restaure tous les plans libres ouverts', () => {
  assert.deepEqual(libreSessionIds({ openLibreIds: [11, 13], espaceId: 13 }), [11, 13])
  assert.deepEqual(libreSessionIds({ espaceId: 7 }), [7])
})

test('les contextes affaire et libre ont des sessions distinctes', () => {
  assert.equal(contexteAtelier('/atelier/libre'), 'libre')
  assert.equal(contexteAtelier('/atelier/plans'), 'affaire')
  assert.notEqual(sessionKeyFor('libre'), sessionKeyFor('affaire'))
})

test('l emprise d un calque tourne utilise les coins monde', () => {
  const corners = layerWorldCorners(
    { x: 10, y: 20, rotation: 90, scale: 1, crop: { x: 0, y: 0, w: 4, h: 2 } },
    { largeur: 4, hauteur: 2 },
  )
  assert.equal(corners.length, 4)
  assert.ok(Math.abs(corners[1].x - 10) < 1e-9)
  assert.ok(Math.abs(corners[1].y - 24) < 1e-9)
})
