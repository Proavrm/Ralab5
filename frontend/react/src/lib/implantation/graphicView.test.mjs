import assert from 'node:assert/strict'
import test from 'node:test'
import { centerTranslation, fitScale, nextZoom, scaleBarLength, zoomAtPoint, zoomPercent } from './graphicView.js'

test('le zoom à la molette change l’échelle autour du pointeur', () => {
  const closer = zoomAtPoint({ scale: 1, x: 0, y: 0, pointerX: 100, pointerY: 40, nextScale: 2 })
  assert.equal(closer.scale, 2)
  assert.equal(closer.x, -100)
  assert.equal(closer.y, -40)
  assert.ok(nextZoom(1, 1) > 1)
  assert.ok(nextZoom(1, -1) < 1)
})

test('l’ajustement fait tenir le document dans la fenêtre', () => {
  const scale = fitScale({ containerWidth: 800, containerHeight: 400, contentWidth: 1600, contentHeight: 400 })
  assert.equal(scale, 0.485)
  const centered = centerTranslation({
    containerWidth: 800,
    containerHeight: 400,
    contentWidth: 1600,
    contentHeight: 400,
    scale,
  })
  assert.equal(centered.x, 12)
  assert.equal(zoomPercent(scale), 49)
})

test('la barre d’échelle reste en pixels sans calibration et en mètres avec un facteur', () => {
  const graphic = scaleBarLength(1)
  assert.equal(graphic.unit, 'px')
  assert.equal(graphic.label.endsWith(' px'), true)
  assert.ok(graphic.screenPx >= 50 && graphic.screenPx <= 160)
  const metric = scaleBarLength(1, { metersPerPixel: 0.25 })
  assert.equal(metric.unit, 'm')
  assert.equal(metric.label.endsWith(' m'), true)
  assert.equal(scaleBarLength(2).unit, 'px')
})
