import assert from 'node:assert/strict'
import test from 'node:test'
import { fitScale, initialPaneWidth, pageNumber, rectangleZone, sourceTarget, zoomAround } from './viewerState.js'

test('la largeur initiale suit l ecran et une largeur deja choisie', () => {
  assert.equal(initialPaneWidth('', 1000), 500)
  assert.equal(initialPaneWidth('640', 1400), 640)
  assert.equal(initialPaneWidth('20', 1400), 700)
})

test('le zoom reste centre sur la zone visible', () => {
  const next = zoomAround({ scale: 1, scrollLeft: 100, scrollTop: 40, clientWidth: 200, clientHeight: 100 }, 2)
  assert.equal(next.left, 300)
  assert.equal(next.top, 130)
})

test('l ajustement utilise la largeur ou la page entiere', () => {
  assert.equal(fitScale('width', { width: 200, height: 400 }, { width: 100, height: 100 }), 0.5)
  assert.equal(fitScale('page', { width: 200, height: 400 }, { width: 100, height: 100 }), 0.25)
})

test('la source ouvre la page indiquee et n invente pas de zone', () => {
  assert.equal(sourceTarget({ original: { page: '3', emplacement: 'tableau' } }).page, 3)
  assert.equal(sourceTarget({ original: { page: '3', emplacement: 'tableau' } }).zone, null)
  assert.deepEqual(sourceTarget({ original: { page: 2, bbox: [10, 20, 40, 60] } }).zone, [10, 20, 40, 60])
  assert.equal(sourceTarget({ original: { emplacement: 'en-tete' } }), null)
  assert.equal(pageNumber('page 12'), 12)
  assert.equal(rectangleZone({ emplacement: 'colonne %' }), null)
})
