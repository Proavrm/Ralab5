import assert from 'node:assert/strict'
import test from 'node:test'
import { previewCacheKey, previewPixelSize, sharedBlob } from './rasterPreview.js'

test('le même document et la même largeur partagent un seul chargement', async () => {
  const src = 'Plans/2026-RA-023/PL1-cache-test.png'
  let calls = 0
  const first = sharedBlob(src, async () => {
    calls += 1
    return { shared: true }
  })
  const second = sharedBlob(src, async () => {
    calls += 1
    return { shared: false }
  })
  assert.equal(await first, await second)
  assert.equal(calls, 1)
  assert.equal(previewCacheKey(src, 2048), previewCacheKey(src, 2048.2))
})

test('changer la résolution d’aperçu ne change pas la taille native', () => {
  const coarse = previewPixelSize(6740, 4768, 1400 / 6740)
  const fine = previewPixelSize(6740, 4768, 1)
  assert.ok(coarse.width < 6740)
  assert.ok(fine.width <= 6740)
  assert.notEqual(coarse.width, fine.width)
})
