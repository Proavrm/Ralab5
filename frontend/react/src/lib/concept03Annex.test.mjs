import assert from 'node:assert/strict'
import test from 'node:test'
import { ANNEX_CARTOUCHE_LABELS, annexPageClass, annexPreviewChangesDocument, reportImplantationPages } from './concept03Annex.js'

test('the annex cartouche keeps the six V8 labels', () => {
  assert.deepEqual(ANNEX_CARTOUCHE_LABELS, [
    'AFFAIRE',
    'CHANTIER',
    'RAPPORT',
    'SURFACE',
    'PLAN DE RÉFÉRENCE',
    'DATE D’ESSAI',
  ])
})

test('portrait and landscape are two page formats and the preview writes nothing', () => {
  assert.equal(annexPageClass('portrait'), 'page annex')
  assert.equal(annexPageClass('landscape'), 'page annex landscape')
  assert.equal(annexPreviewChangesDocument(), false)
  assert.equal(reportImplantationPages().length, 1)
  assert.equal(reportImplantationPages([{ orientation: 'landscape' }, { orientation: 'portrait' }]).length, 2)
})
